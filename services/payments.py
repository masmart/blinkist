"""Payment gateways.

To add one, write a ``Gateway`` subclass, list it in ``GATEWAYS`` and set
``PAYMENT_GATEWAY`` to its name. Nothing else in the project needs to change.
"""
from typing import NamedTuple

from flask import current_app, url_for


class PaymentFailed(Exception):
    """The gateway says that this order was not paid."""


class PaymentUnavailable(Exception):
    """The gateway gave no clear answer; the order can be checked again."""


class Started(NamedTuple):
    authority: str
    redirect_url: str


class Gateway:
    name = ''

    def start(self, order, callback_url):
        """Open a payment and return ``Started``.

        ``order.amount`` is in toman; multiply by ten for a gateway that takes
        rial. Raise ``PaymentUnavailable`` when the gateway cannot be reached.
        """
        raise NotImplementedError

    def verify(self, order, params):
        """Ask the gateway whether ``order`` was paid and return its receipt.

        Use ``order.authority`` and ``order.amount`` for that. ``params`` came
        through the visitor's browser: it can be forged, and it is empty when
        an order is checked again. Raise ``PaymentFailed`` for a clear no and
        ``PaymentUnavailable`` for a timeout or an unreadable answer. An order
        that the gateway has already confirmed must return its receipt again.
        """
        raise NotImplementedError


class TestGateway(Gateway):
    """A pretend bank page for development. No money moves."""
    name = 'test'
    __test__ = False

    def start(self, order, callback_url):
        return Started(f'test-{order.token}', url_for('subscription_bp.test_gateway_view', token=order.token))

    def verify(self, order, params):
        if params.get('result') == 'ok':
            return f'TEST-{order.id}'
        if params.get('result') == 'cancel':
            raise PaymentFailed('cancelled')
        raise PaymentUnavailable('no answer yet')


GATEWAYS = {gateway.name: gateway for gateway in (TestGateway,)}


def check_configuration(app):
    """Stop at startup rather than at the first customer."""
    name = app.config['PAYMENT_GATEWAY']
    if name and name not in GATEWAYS:
        raise RuntimeError(f'Unknown PAYMENT_GATEWAY: {name}')
    if name == TestGateway.name and not app.config['ALLOW_TEST_GATEWAY']:
        raise RuntimeError('The test gateway gives access without payment and is off in production')


def get_gateway(name=None):
    """Return the named gateway, or the configured one; None when unset."""
    name = name or current_app.config['PAYMENT_GATEWAY']
    if name == TestGateway.name and not current_app.config['ALLOW_TEST_GATEWAY']:
        return None
    return GATEWAYS[name]() if name in GATEWAYS else None
