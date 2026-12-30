"""Application-owned demonstration guidance; never a business policy or live account result."""
import hashlib
import json
import re

GUIDE_VERSION = 1
GUIDES = {
    'account': ('Account access', 'Use the recovery option on the official sign-in page for your service. Check that you are using the intended account email. If recovery fails, record the error message for a support reviewer. Never share passwords, recovery codes or one-time codes in this conversation.'),
    'payment': ('Payment or duplicate charge', 'A support reviewer needs the transaction reference, transaction date and a description of the charge to investigate. Do not share a full card number or security code. This demonstration cannot inspect transactions, determine whether a charge is duplicated or issue a refund.'),
    'delivery': ('Order or delivery', 'Find the order reference in your confirmation and check the tracking link provided by the seller, if available. A support reviewer can use the order reference and a description of the delivery issue to investigate. This demonstration cannot access a live order or tracking record.'),
    'refund': ('Refund status', 'A support reviewer needs the order or refund reference and a description of the issue to check the relevant record and applicable policy. This demonstration cannot confirm a refund, promise a completion date or change a payment.'),
    'subscription': ('Subscription or cancellation', 'Check the subscription settings in the official service for the available management options. Ask a support reviewer to confirm the applicable cancellation terms before proceeding. This demonstration cannot change a subscription or confirm that it has been cancelled.'),
    'other': ('Another issue', 'This issue needs human review. Describe what you were trying to do, what happened and what outcome you need. Do not include passwords, one-time codes or full payment-card details. Request human help to place the saved conversation in the review queue.'),
}


def source(topic):
    title, text = GUIDES[topic]
    return {'id': 'demo-'+topic, 'version': GUIDE_VERSION, 'title': title, 'text': text,
            'scope': 'Demonstration guidance; not an organization-approved support policy.',
            'sha256': hashlib.sha256(json.dumps({'title': title, 'text': text, 'version': GUIDE_VERSION}, sort_keys=True).encode()).hexdigest()}


def topics(text):
    """Suggest topics for explicit selection, never infer confirmed needs or actions."""
    text = text.casefold()
    patterns = {'account': r'\b(login|log in|sign in|password|account access|access my account)\b',
                'payment': r'\b(charge[ds]?|payment|paid|billing|twice|duplicate)\b',
                'delivery': r'\b(order|delivery|shipping|parcel|tracking|package)\b',
                'refund': r'\brefund\b', 'subscription': r'\b(subscription|subscribe|unsubscribe|cancellation|cancel)\b'}
    return [key for key, pattern in patterns.items() if re.search(pattern, text)]
