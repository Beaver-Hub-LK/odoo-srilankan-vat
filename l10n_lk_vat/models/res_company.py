from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

DEFAULT_COPY_LABELS = "Original - Customer\nDuplicate - Accounts\nTriplicate - Stores\nQuadruplicate - Customer Copy"


class ResCompany(models.Model):
    _inherit = "res.company"

    # ── Kill switch ──────────────────────────────────────────────────────────
    l10n_lk_vat_enabled = fields.Boolean(
        string="Enable Sri Lanka VAT Compliance",
        help="Activates gazette-compliant Tax Invoice format, custom invoice serial numbers, "
        "and the VAT Layout Designer for this company.",
    )

    # ── Layout designer settings ─────────────────────────────────────────────
    l10n_lk_vat_layout = fields.Selection(
        selection=[("gazette_default", "Gazette Default")],
        string="VAT Invoice Layout",
        default="gazette_default",
        help="The layout template used when printing VAT-compliant invoices.",
    )
    l10n_lk_vat_show_logo = fields.Boolean(
        string="Show Logo on VAT Invoice",
        default=False,
        help="Optionally display the company logo on the VAT invoice. The gazette format does not require a logo.",
    )
    l10n_lk_vat_signatory_name = fields.Char(
        string="Authorized Signatory Name",
        help="Name of the person authorized to sign VAT invoices. "
        "Printed in the signature area at the bottom of the document.",
    )
    l10n_lk_vat_signatory_designation = fields.Char(
        string="Authorized Signatory Designation",
        help='Job title of the authorized signatory (e.g. "Finance Manager").',
    )
    l10n_lk_vat_footer_text = fields.Text(
        string="VAT Invoice Footer",
        help="Footer text printed at the bottom of all VAT invoices (e.g. bank details, terms & conditions).",
    )
    l10n_lk_vat_show_signature_box = fields.Boolean(
        string="Show Blank Signature Box",
        default=False,
        help="Print a blank box at the bottom of the invoice for a wet signature.",
    )
    l10n_lk_vat_show_amount_in_words = fields.Boolean(
        string="Show Total Amount in Words",
        default=True,
        help="Print the total amount spelled out in words below the totals table on the VAT invoice.",
    )
    l10n_lk_vat_rate = fields.Float(
        string="VAT Rate (%)",
        default=18.0,
        digits=(5, 2),
        help="Current VAT rate as published in the gazette. Printed on the invoice "
        'in the "VAT Amount (Total Value of Supply @ X%)" label.',
    )

    # ── Copy set (Original / Duplicate / Triplicate / ...) ─────────────────
    l10n_lk_vat_copy_set_enabled = fields.Boolean(
        string="Print Copy Set on Original",
        default=False,
        help="When enabled, the ORIGINAL print of a Tax Invoice / Credit Note / Debit Note renders "
        "the document once per label below, in a single PDF, with the label printed under the "
        "title. COPY ONLY reprints always render a single copy.",
    )
    l10n_lk_vat_copy_labels = fields.Text(
        string="Copy Set Labels",
        default=DEFAULT_COPY_LABELS,
        help="One label per line. Each line produces one copy of the document in the original print.",
    )

    # ── Gazette 4.2 / circular 4.8: Tax Invoice = VAT-taxable supplies only ─
    l10n_lk_vat_block_exempt_on_tax_invoice = fields.Boolean(
        string="Block Exempt Lines on Tax Invoices",
        default=False,
        help="When enabled, posting a document flagged 'Print as Tax Invoice' is blocked if any "
        "product line carries no VAT or only 0% / exempt taxes (gazette 2481/22 clause 4.2). "
        "When disabled, only a warning banner is shown on the invoice form, because the IRD "
        "circular allows exempt supplies that are an integral part of a taxable supply to be "
        "disclosed separately.",
    )

    # ── Social Security Contribution Levy (SSCL Act No. 25 of 2022) ─────────
    l10n_lk_sscl_enabled = fields.Boolean(
        string="Charge SSCL on Sales",
        help="Adds the Social Security Contribution Levy to customer invoices as its own tax line. "
        "VAT is then computed on the value including SSCL.",
    )
    l10n_lk_sscl_rate = fields.Float(
        string="SSCL Rate (%)",
        default=2.5,
        digits=(5, 3),
        help="Rate charged on the invoice. The statutory levy is 2.5%.",
    )
    l10n_lk_sscl_liable_percent = fields.Float(
        string="SSCL Liable Turnover (%)",
        default=85.0,
        digits=(5, 2),
        help="Share of turnover liable to SSCL when the levy payable is estimated: manufacturers 85%, "
        "wholesale / retail 50% (registered distributors 25%), services and importers 100%.",
    )
    l10n_lk_sscl_tax_id = fields.Many2one(
        "account.tax", string="SSCL Sales Tax", readonly=True, copy=False, check_company=True
    )

    def write(self, vals):
        res = super().write(vals)
        if {"l10n_lk_sscl_enabled", "l10n_lk_sscl_rate"} & set(vals):
            self.filtered("l10n_lk_sscl_enabled")._l10n_lk_sscl_setup()
        return res

    def _l10n_lk_sscl_setup(self):
        """Create (or re-rate) the SSCL sales tax, with its own tax group and payable account.

        The tax is applied before VAT and affects the base of the taxes that follow,
        so VAT is charged on value + SSCL.
        """
        for company in self:
            company = company.with_company(company)
            rate = company.l10n_lk_sscl_rate
            name = _("SSCL %s%%", f"{rate:g}")
            tax = company.l10n_lk_sscl_tax_id
            price_mode = company._l10n_lk_sscl_price_mode()
            if tax:
                vals = {}
                if tax.amount != rate:
                    vals.update({"amount": rate, "name": name, "invoice_label": name})
                if tax.price_include_override != price_mode:
                    vals["price_include_override"] = price_mode
                if vals:
                    tax.write(vals)
                continue
            Account = company.env["account.account"]
            account = Account.search(
                [("company_ids", "in", company.ids), ("name", "=", "SSCL Payable")], limit=1
            ) or Account.create(
                {
                    "name": "SSCL Payable",
                    "code": company._l10n_lk_sscl_free_code(),
                    "account_type": "liability_current",
                    "company_ids": [(6, 0, company.ids)],
                }
            )
            group = company.env["account.tax.group"].create(
                {
                    "name": "SSCL",
                    "company_id": company.id,
                    "country_id": company.account_fiscal_country_id.id,
                    "sequence": 0,
                }
            )
            lines = [
                (0, 0, {"repartition_type": "base"}),
                (0, 0, {"repartition_type": "tax", "account_id": account.id}),
            ]
            company.l10n_lk_sscl_tax_id = company.env["account.tax"].create(
                {
                    "name": name,
                    "invoice_label": name,
                    "description": _("Social Security Contribution Levy"),
                    "amount_type": "percent",
                    "amount": rate,
                    "type_tax_use": "sale",
                    "sequence": 0,  # before VAT
                    "include_base_amount": True,  # VAT is charged on value + SSCL
                    "tax_group_id": group.id,
                    "company_id": company.id,
                    "country_id": company.account_fiscal_country_id.id,
                    "l10n_lk_is_sscl": True,
                    # Same price mode as the company's VAT: with VAT-inclusive prices SSCL must be
                    # inclusive too, otherwise VAT is not charged on value + SSCL.
                    "price_include_override": price_mode,
                    "invoice_repartition_line_ids": lines,
                    "refund_repartition_line_ids": lines,
                }
            )

    def _l10n_lk_sscl_price_mode(self):
        """'tax_included' when the company's active VAT sales taxes are price-included, else 'tax_excluded'."""
        self.ensure_one()
        vat = self.env["account.tax"].search([
            ("company_id", "=", self.id), ("type_tax_use", "=", "sale"), ("amount_type", "=", "percent"),
            ("amount", ">", 0), ("l10n_lk_is_sscl", "=", False), ("active", "=", True),
        ])
        return "tax_included" if vat and all(t.price_include for t in vat) else "tax_excluded"

    def _l10n_lk_sscl_free_code(self):
        self.ensure_one()
        Account = self.env["account.account"].with_company(self)
        for number in range(221500, 221600, 10):
            if not Account.search_count([("company_ids", "in", self.ids), ("code", "=", str(number))], limit=1):
                return str(number)
        return "SSCL"

    def _l10n_lk_sscl_apply_to_products(self):
        """Add the SSCL tax to every product sold with a positive sales tax (VAT) of this company."""
        self.ensure_one()
        tax = self.l10n_lk_sscl_tax_id
        if not tax:
            return self.env["product.template"]
        templates = (
            self.env["product.template"]
            .search([("sale_ok", "=", True), ("taxes_id.company_id", "=", self.id), ("taxes_id.amount", ">", 0)])
            .filtered(lambda t: tax not in t.taxes_id)
        )
        templates.write({"taxes_id": [(4, tax.id)]})
        return templates

    def _l10n_lk_vat_copy_label_list(self):
        """Return the cleaned list of copy-set labels (empty lines dropped)."""
        self.ensure_one()
        return [line.strip() for line in (self.l10n_lk_vat_copy_labels or "").splitlines() if line.strip()]

    # ── Constraints ──────────────────────────────────────────────────────────

    @api.constrains("l10n_lk_sscl_rate", "l10n_lk_sscl_liable_percent")
    def _check_l10n_lk_sscl(self):
        for company in self:
            if not (0 <= company.l10n_lk_sscl_rate <= 100 and 0 <= company.l10n_lk_sscl_liable_percent <= 100):
                raise ValidationError(_("SSCL rate and liable turnover must be between 0 and 100 percent."))

    @api.constrains("l10n_lk_vat_rate")
    def _check_l10n_lk_vat_rate(self):
        for company in self:
            if not (0 <= company.l10n_lk_vat_rate <= 100):
                raise ValidationError(_("VAT Rate must be between 0 and 100 percent."))

    @api.constrains("l10n_lk_vat_enabled")
    def _check_journals_have_unit_code(self):
        """Block enabling VAT compliance when Sales journals are missing a unit code.

        The per-journal constraint fires when a journal is saved, but does not
        retroactively validate existing journals. This company-level constraint
        catches that gap when the kill switch is toggled on.
        """
        for company in self:
            if not company.l10n_lk_vat_enabled:
                continue
            missing = self.env["account.journal"].search(
                [
                    ("company_id", "=", company.id),
                    ("type", "=", "sale"),
                    ("l10n_lk_vat_unit_code", "=", False),
                ]
            )
            if missing:
                names = ", ".join(f'"{j.name}"' for j in missing)
                raise ValidationError(
                    _(
                        "Cannot enable Sri Lanka VAT Compliance: the following Sales "
                        "journals have no VAT Unit Code (QQQQ): %s\n\n"
                        "Set the VAT Unit Code on each Sales journal first.",
                        names,
                    )
                )
