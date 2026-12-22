"""Exercise a real guided conversation, source display, persistence and retry behavior."""
import argparse
import asyncio
from pathlib import Path
import socket
import tempfile
from playwright.async_api import async_playwright, expect
from check_installed import fixture
from check_request_workflow import start_server


async def check(base, out):
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(viewport={'width':1440,'height':1000})
        errors = []; page.on('pageerror', lambda error: errors.append(str(error)))
        await page.goto(base)
        await page.locator('#ticket').fill('I cannot access my account and I was charged twice.')
        await page.locator('#start-support-chat').click()
        host = page.locator('#support-chat')
        await expect(host.locator('.chat-messages li')).to_have_count(2)
        identifier = page.url.split('#request/')[1]
        original = await (await page.request.get(base+'/requests/'+identifier)).json()
        assert original['prediction'] is None
        await host.locator('.chat-topic-buttons').get_by_role('button',name='Account access',exact=False).click()
        await expect(host.locator('.chat-source')).to_have_count(1)
        await host.locator('.chat-source summary').click()
        await expect(host.locator('.chat-source')).to_contain_text('Never share passwords')
        await host.get_by_role('button',name='This helped',exact=True).click()
        await expect(host.locator('.chat-needs')).to_contain_text('Customer reports fixed')
        await host.locator('.chat-topic-buttons').get_by_role('button',name='Payment or duplicate charge',exact=False).click()
        await expect(host.locator('.chat-needs li')).to_have_count(2)
        await expect(host.locator('.chat-needs')).to_contain_text('Guidance offered')
        # Keep an unsent draft when explicitly refreshing the conversation.
        await host.locator('textarea').fill('Unsent question 😀')
        await host.get_by_role('button',name='Reload conversation').click()
        await expect(host.locator('textarea')).to_have_value('Unsent question 😀')
        # An acknowledged write with a lost response must not duplicate the turn.
        keys = []
        async def lost_response(route):
            keys.append(route.request.post_data_json['client_turn_id'])
            response = await route.fetch()
            if len(keys) == 1:
                await route.fulfill(status=503,json={'detail':'Simulated response loss; retry the same send.'})
            else:
                await route.fulfill(response=response)
        await page.route('**/conversation', lambda route: lost_response(route) if route.request.method=='POST' else route.continue_())
        await host.locator('textarea').fill('<img src=x onerror="window.chatInjected=true"> More details 😀')
        await host.get_by_role('button',name='Send message',exact=True).click()
        await expect(host.locator('.chat-error')).to_contain_text('Simulated response loss')
        await expect(host.locator('textarea')).not_to_have_value('')
        await host.get_by_role('button',name='Send message',exact=True).click()
        await expect(host.locator('textarea')).to_have_value('')
        assert len(keys)==2 and keys[0]==keys[1]
        assert not await page.evaluate('Boolean(window.chatInjected)')
        await page.unroute('**/conversation')
        saved = await (await page.request.get(base+f'/requests/{identifier}/conversation')).json()
        assert len(saved['messages']) == 10
        await page.reload(); await expect(host.locator('.chat-messages li')).to_have_count(10)
        await host.locator('.chat-topic-buttons').get_by_role('button',name='Account access',exact=False).click()
        await expect(host.locator('.chat-needs li').first).to_contain_text('Customer reports fixed')
        await expect(host.get_by_role('button',name='This helped',exact=True)).to_be_disabled()
        await host.locator('textarea').fill('My recovery link expired')
        await host.get_by_role('button',name='Send message',exact=True).click()
        await expect(host.locator('.chat-messages li').last).to_contain_text('most recent link')
        await expect(host.locator('.chat-messages li').last.locator('.chat-source')).to_contain_text('Expired recovery link')
        await host.get_by_role('button',name='Still need help',exact=True).click()
        await expect(host.locator('.chat-needs')).to_contain_text('Follow-up needed')
        await host.get_by_role('button',name='Add another issue of this type',exact=True).click()
        await expect(host.locator('.chat-needs li')).to_have_count(3)
        await host.get_by_role('button',name='This helped',exact=True).click()
        await expect(host.locator('.chat-needs li').last).to_contain_text('Customer reports fixed')
        await host.locator('.chat-topic-buttons').get_by_role('button',name='Payment or duplicate charge',exact=False).click()
        await host.locator('.chat-topic-buttons').get_by_role('button',name='Account access',exact=False).click()
        await expect(host.locator('.chat-error')).to_contain_text('Several saved issues')
        await host.locator('.chat-needs li').last.get_by_role('button').click()
        await expect(host.locator('.chat-error')).to_be_hidden()
        await expect(host.locator('.chat-needs li').last).to_contain_text('Customer reports fixed')
        for width in [1440,768,390,320]:
            await page.set_viewport_size({'width':width,'height':1000})
            assert await page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
            await host.screenshot(path=str(out/f'chat-{width}.png'))
        await host.get_by_role('button',name='Request human help',exact=True).click()
        await expect(host.locator('.chat-status')).to_contain_text('no external team was notified')
        record = await (await page.request.get(base+'/requests/'+identifier)).json()
        assert record['status']=='needs_clarification' and record['history'][-1]['action']=='chat_handoff'
        queue = await (await page.request.get(base+'/requests?queue=review')).json()
        assert queue['items'][0]['id']==identifier
        assert record['message']==original['message'] and record['prediction'] is None
        async with page.expect_download() as pending_download:
            await host.get_by_role('button',name='Download handoff packet',exact=True).click()
        download = await pending_download.value
        import json
        packet=json.loads(Path(await download.path()).read_bytes())
        assert packet['request_id']==identifier and len(packet['issues'])==3
        assert packet['handoff_requested'] and packet['external_team_notified'] is False
        assert packet['requires_human_review']
        assert not errors, errors
        await browser.close()
    print('Guided chat passed: topic confirmation, separate outcomes, source snapshots, explicit save, lost-response retry, reload, safe text rendering, handoff and responsive layouts.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifacts',type=Path,required=True)
    out = parser.parse_args().artifacts.resolve(); out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory);model=fixture(root)
        with socket.socket() as probe:
            probe.bind(('127.0.0.1',0)); port=probe.getsockname()[1]
        with (out/'server.log').open('w') as log:
            server=start_server(model,root/'requests.sqlite3',port,log)
            try: asyncio.run(check(f'http://127.0.0.1:{port}',out))
            finally: server.terminate(); server.wait(timeout=10)


if __name__=='__main__': main()
