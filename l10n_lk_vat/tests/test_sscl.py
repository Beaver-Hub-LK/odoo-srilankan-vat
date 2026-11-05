from odoo import Command
from odoo.tests import tagged

from .common import L10nLkVatCommon


@tagged("post_install", "-at_install")
class TestL10nLkSscl(L10nLkVatCommon):
    """Social Security Contribution Levy: own tax line, VAT charged on value + SSCL."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vat18 = cls.env["account.tax"].create(
            {"name": "VAT 18% (test)", "amount": 18.0, "amount_type": "percent", "type_tax_use": "sale"}
        )
        cls.env.company.l10n_lk_sscl_enabled = True
        cls.sscl = cls.env.company.l10n_lk_sscl_tax_id

    def _invoice(self, taxes, move_type="out_invoice"):
        return self._make_invoice(
            move_type=move_type, post=True, line_vals={"price_unit": 1000.0, "tax_ids": [Command.set(taxes.ids)]}
        )

    def test_setup_creates_tax(self):
        self.assertTrue(self.sscl.l10n_lk_is_sscl)
        self.assertEqual(self.sscl.amount, 2.5)
        self.assertTrue(self.sscl.include_base_amount)
        self.assertLess(self.sscl.sequence, self.vat18.sequence)
        account = self.sscl.invoice_repartition_line_ids.filtered(lambda r: r.repartition_type == "tax").account_id
        self.assertEqual(account.name, "SSCL Payable")
        # changing the rate re-rates the same tax
        self.env.company.l10n_lk_sscl_rate = 3.0
        self.assertEqual(self.env.company.l10n_lk_sscl_tax_id, self.sscl)
        self.assertEqual(self.sscl.amount, 3.0)

    def test_vat_is_charged_on_value_plus_sscl(self):
        inv = self._invoice(self.sscl + self.vat18)
        self.assertAlmostEqual(inv.amount_untaxed, 1000.0)
        self.assertAlmostEqual(inv.l10n_lk_sscl_amount, 25.0)
        self.assertAlmostEqual(inv.amount_tax - inv.l10n_lk_sscl_amount, 184.5)  # 18% of 1,025.00
        self.assertAlmostEqual(inv.amount_total, 1209.5)
        self.assertAlmostEqual(inv.l10n_lk_sscl_amount_signed, 25.0)
        refund = self._invoice(self.sscl + self.vat18, move_type="out_refund")
        self.assertAlmostEqual(refund.l10n_lk_sscl_amount, 25.0)
        self.assertAlmostEqual(refund.l10n_lk_sscl_amount_signed, -25.0)

    def test_print_shows_sscl_ladder(self):
        html = self._render_html(self._invoice(self.sscl + self.vat18))
        self.assertIn("Value of Goods / Services", html)
        self.assertIn("SSCL @ 2.5%", html)
        self.assertIn("1,025.00", html)  # total value of supply including SSCL
        self.assertIn("184.50", html)
        self.assertIn("1,209.50", html)
        # without SSCL the gazette ladder is unchanged
        plain = self._render_html(self._invoice(self.vat18))
        self.assertNotIn("SSCL", plain)
        self.assertIn("180.00", plain)

    def test_apply_to_products(self):
        self.product_a.taxes_id = [Command.set(self.vat18.ids)]
        self.product_b.taxes_id = [Command.clear()]
        self.env.company._l10n_lk_sscl_apply_to_products()
        self.assertIn(self.sscl, self.product_a.taxes_id)
        self.assertNotIn(self.sscl, self.product_b.taxes_id)
