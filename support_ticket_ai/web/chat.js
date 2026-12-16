// Guided conversation: responses and source passages come from the local support guide.
const node = (tag, text = '', className = '') => {
  const el = document.createElement(tag); el.textContent = text; el.className = className; return el;
};
export function initChat(host, api, parentChanged) {
  host.innerHTML = `<div class="chat-heading"><div><p class="eyebrow">GUIDED SUPPORT</p><h2 tabindex="-1">Work through your request</h2></div><button class="text-button chat-reload" type="button">Reload conversation</button></div>
    <p class="chat-scope">Demonstration guidance · no live account access. Messages are saved locally when you send or choose an action.</p>
    <p class="chat-status" role="status"></p><p class="chat-error form-error" role="alert" hidden></p>
    <div class="chat-layout"><div><ol class="chat-messages" aria-label="Saved conversation"></ol>
    <form class="chat-form"><label for="chat-message">Your message</label><textarea id="chat-message" rows="3" maxlength="4000" placeholder="Describe what you need help with. Do not include passwords or full card details."></textarea>
    <div class="chat-compose-actions"><span class="technical-note">Up to 2,000 characters. Sending does not execute a business action.</span><button class="primary-button chat-send" type="submit">Send message</button></div></form></div>
    <aside class="chat-topics"><h3>Choose an issue</h3><p class="technical-note">Topic suggestions are unconfirmed. Choose each issue you want help with.</p><div class="chat-topic-buttons"></div><h3>Your issues</h3><ul class="chat-needs"></ul>
    <div class="chat-outcomes"><button class="secondary-button chat-helped" type="button">This helped</button><button class="primary-button chat-handoff" type="button">Request human help</button></div></aside></div>`;
  const find = (selector) => host.querySelector(selector);
  const input = find('textarea'), error = find('.chat-error'), status = find('.chat-status');
  let id = null, data = null, busy = false, epoch = 0, sendKey = null, parentStatus = null;
  const drafts = new Map();
  function feedback(text = '') { error.textContent = text; error.hidden = !text; }
  function controls() {
    for (const button of host.querySelectorAll('button')) button.disabled = busy || !data || data.read_only;
    find('.chat-reload').disabled = busy || !id;
    input.disabled = busy || !data || data.read_only;
    find('.chat-helped').disabled = busy || !data || data.read_only || !data.needs.some(n => n.topic === data.active_topic && n.status === 'guidance_offered');
    find('.chat-send').disabled = busy || !data || data.read_only || !input.value.trim() || Array.from(input.value).length > 2000;
    host.setAttribute('aria-busy', String(busy));
  }
  function render() {
    find('.chat-messages').replaceChildren(...data.messages.map(message => {
      const item = node('li', '', `chat-message chat-${message.role}`);
      item.append(node('strong', message.role === 'customer' ? 'Customer' : 'Support guide'), node('p', message.text));
      for (const source of message.sources) {
        const details = node('details', '', 'chat-source');
        details.append(node('summary', `Source: ${source.title} · version ${source.version}`), node('p', source.text), node('p', source.scope, 'technical-note'));
        item.append(details);
      }
      return item;
    }));
    find('.chat-topic-buttons').replaceChildren(...data.topics.map(topic => {
      const button = node('button', topic.title, 'secondary-button'); button.type = 'button';
      button.setAttribute('aria-pressed', String(data.active_topic === topic.id));
      if (data.suggested_topics.includes(topic.id)) button.append(node('span', ' Suggested', 'chat-suggestion'));
      button.addEventListener('click', () => turn('choose_topic', topic.id)); return button;
    }));
    const labels = {guidance_offered:'Guidance offered', customer_reports_fixed:'Customer reports fixed', human_help_requested:'Human help requested'};
    find('.chat-needs').replaceChildren(...data.needs.map(need => {
      const item = node('li'); item.append(node('strong', need.title), node('span', labels[need.status])); return item;
    }));
    if (!data.needs.length) find('.chat-needs').append(node('li', 'No issue selected yet.'));
    status.textContent = data.read_only ? 'Read-only conversation. Reopen the request above to continue.' : data.handoff_requested
      ? 'Human help was requested. The transcript is saved with this request; no external team was notified.'
      : 'Choose a topic for guidance, then record whether it helped. You can work through several issues.';
    controls();
  }
  async function turn(action, topic = null) {
    if (!data || busy || data.read_only) return;
    const text = action === 'message' ? input.value : '';
    if (action === 'message' && (!text.trim() || Array.from(text).length > 2000)) return;
    const ticket = id, token = epoch, body = {revision:data.revision, action, text, topic};
    const signature = JSON.stringify(body);
    if (!sendKey || sendKey.signature !== signature) sendKey = {signature, id:crypto.randomUUID()};
    body.client_turn_id = sendKey.id;
    busy = true; feedback(); controls();
    try {
      const result = await api(`/requests/${ticket}/conversation`, {method:'POST',body:JSON.stringify(body)});
      if (token !== epoch) return;
      data = result; sendKey = null;
      if (action === 'message') { input.value = ''; drafts.delete(id); }
      render();
      if (action === 'handoff') parentChanged(ticket);
      status.textContent = action === 'message' ? 'Message saved. The support guide has replied below.' : status.textContent;
    } catch (failure) { if (token === epoch) feedback(failure.message); }
    finally { if (token === epoch) { busy = false; controls(); if (action === 'message' && !error.hidden) input.focus(); } }
  }
  input.addEventListener('input', () => { drafts.set(id, input.value); controls(); });
  find('form').addEventListener('submit', event => { event.preventDefault(); turn('message'); });
  find('.chat-helped').addEventListener('click', () => turn('resolved'));
  find('.chat-handoff').addEventListener('click', () => turn('handoff'));
  find('.chat-reload').addEventListener('click', () => load({id, status:parentStatus}));
  async function load(record) {
    if (id) drafts.set(id, input.value);
    const changed = id !== record.id; id = record.id; parentStatus = record.status;
    const ticket = id, token = ++epoch;
    busy = true; data = null; sendKey = null; feedback();
    input.value = drafts.get(id) || '';
    if (changed) find('.chat-messages').replaceChildren();
    status.textContent = 'Loading saved conversation…'; controls();
    try {
      const result = await api(`/requests/${ticket}/conversation`);
      if (token !== epoch) return;
      data = result; render();
    } catch (failure) { if (token === epoch) { feedback(failure.message); status.textContent = 'Conversation unavailable. Your unsent message is kept.'; } }
    finally { if (token === epoch) { busy = false; controls(); } }
  }
  return {load, focus:() => {find('h2').focus(); host.scrollIntoView({block:'start',behavior:'instant'});}};
}
