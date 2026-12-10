"""
ZUGFeRD PDF/A-3 Generator matching Eurotextiles UI Design layout.
Renders visual invoice document in German ('de') or English ('en')
and embeds ZUGFeRD XML via Factur-X for EN16931 compliance.
"""

import io
import os
from decimal import Decimal
import facturx
from django.conf import settings
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer, Table, TableStyle, Image
)

from .base_mapper import ZUGFeRDInvoiceData


TRANSLATIONS = {
    'de': {
        'customer_code': 'Kunden Nr',
        'shipment_no': 'Versand Nr',
        'vat_id': 'KD. USt-IdNr.',
        'date': 'Datum',
        'confirmation_no': 'Auftragsbestätigung Nr',
        'order_no': 'Kunden Bestellung Nr',
        'invoice_title': 'Rechnung',
        'invoice_no_prefix': 'Rechnung No',
        's_no': 'Pos',
        'quantity': 'Menge',
        'description': 'Produktbeschreibung',
        'price': 'Einzelpreis',
        'total': 'Gesamtpreis',
        'net_value': 'Gesamt Netto',
        'vat': '0% USt.',
        'tax_free': '(Steuerfreie innergemeinschaftliche Lieferung)',
        'grand_total': 'Gesamtbetrag',
        'payment_terms': 'Zahlungsbedingungen',
        'delivery_terms': 'Lieferung',
        'bank': 'Bankverbindung',
        'terms0': 'Es gelten die Allgemeinen Geschäftsbedingungen (AGB) der Eurotextiles GmbH & Co. KG. Minderungen von Qualität/Stückzahl der Ware müssen uns vor Benutzung, aber in jedem Fall innerhalb von 7 Tagen nach Erhalt der Ware schriftlich mitgeteilt werden. Ware, die bereits gewaschen oder benutzt wurde, ist von der Reklamation ausgeschlossen.',
        'terms1': 'Hinweis nach Bundesdatenschutzgesetz: Wir arbeiten mit EDV und haben Ihren Namen und die sonst im Rahmen der Angelegenheit benötigten Daten gespeichert. Eine Übermittlung an Dritte findet nicht statt.',
        'terms2': 'Es gelten unsere Allgemeinen Geschäftsbedingungen. Abweichungen von Qualität/Stückzahl der Ware müssen uns vor Benutzung, aber in jedem Fall innerhalb von 7 Tagen nach Erhalt der Ware schriftlich mitgeteilt werden. Ware die bereits gewaschen oder benutzt wurde ist von der Reklamation ausgeschlossen.',
        'terms3': 'Bis zum vollständigen Eingang aller Zahlungen verbleibt die Ware im Eigentum der Fa. Eurotextiles GmbH & Co. KG. Bei Vertragsverletzung des Käufers, einschließlich Zahlungsverzug, ist die Fa. Eurotextiles GmbH & Co. KG berechtigt, die Ware zurückzufordern. Soweit der Kaufpreis nicht vollständig bezahlt ist, hat der Käufer die Fa. Eurotextiles GmbH & Co. KG unverzüglich schriftlich davon in Kenntnis zu setzen, wenn die Ware mit Rechten Dritter belastet oder sonstigen Eingriffen Dritter ausgesetzt wird.',
        'no_products': 'Keine Produkte in der Rechnung gefunden.'
    },
    'en': {
        'customer_code': 'Customer Code',
        'shipment_no': 'Shipment No',
        'vat_id': 'Customer Vat-ID.',
        'date': 'Date',
        'confirmation_no': 'Confirmation No',
        'order_no': 'Order No',
        'invoice_title': 'Invoice',
        'invoice_no_prefix': 'Invoice No',
        's_no': 'S.No',
        'quantity': 'Quantity',
        'description': 'Product Description',
        'price': 'Price',
        'total': 'Total',
        'net_value': 'Net Value',
        'vat': '0% Vat',
        'tax_free': '(Steuerfrei Innergemeinschaftliche Lieferung)',
        'grand_total': 'Total',
        'payment_terms': 'Payment Terms',
        'delivery_terms': 'Delivery',
        'bank': 'Bank',
        'terms0': 'It is the General Terms and Conditions (GTC) of Eurotextiles GmbH & Co. KG. Downgrades of quality / quantity of goods must be given in writing before use, but in any case 7 days after receipt of the goods. Goods that are washed or washed are excluded from the complaint.',
        'terms1': 'Note according to the Federal Data Protection Act: We work with EDP and have stored your name and the data otherwise required in the context of the matter. A transmission to third does not take place.',
        'terms2': 'Our general terms of business apply. Any quality/quantity variations have to be notified to us before using the goods but not later than 7 days on receipt of the goods. No claims will be accepted after washing/using the goods.',
        'terms3': 'Until the receipt of all payments the goods stay in ownership of the company Eurotextiles GmbH & Co. KG. In case of contract breach, including delayed payment, the company Eurotextiles GmbH & Co. KG is entitled to demand back the goods. If the purchase price is not fully payed the customer has to inform the company Eurotextiles GmbH & Co. KG immediately in writing if the goods get burdened with rights of a third party or get exposed to any intervention of a third party.',
        'no_products': 'No products found in invoice.'
    }
}


class ZUGFeRDPDFGenerator:
    """
    Renders visual invoice PDF matching Eurotextiles UI layout (German or English) and embeds ZUGFeRD XML.
    """

    def __init__(self, data: ZUGFeRDInvoiceData, lang: str = None):
        self.data = data
        lang_key = lang or getattr(data, 'lang', 'de')
        self.t = TRANSLATIONS.get(str(lang_key).lower() if lang_key else 'de', TRANSLATIONS['de'])

    def _draw_page_decorations(self, canvas, doc):
        """
        Dynamically renders the vertical left sidebar brand and 3-column Eurotextiles footer.
        """
        canvas.saveState()

        # 1. LEFT SIDEBAR (#e7f0f6 background with vertical company brand)
        canvas.setFillColor(colors.HexColor('#e7f0f6'))
        canvas.rect(0, 0, 38, 841.89, fill=1, stroke=0)

        canvas.setFillColor(colors.HexColor('#0876b8'))
        canvas.setFont('Helvetica-Bold', 20)
        canvas.rotate(90)
        brand_name = (self.data.seller.name or "INVOICE").upper()
        canvas.drawString(344, -27, brand_name[:25])
        canvas.restoreState()

        # 2. FOOTER (3 columns separated, top line at y=68)
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor('#9da6ad'))
        canvas.setLineWidth(0.75)
        canvas.line(48, 68, 570, 68)

        # Column 1: Seller Address & Bank Info
        y = 58
        bank_name = (self.data.payment.bank_name if self.data.payment and self.data.payment.bank_name else "")
        raw_iban = (self.data.payment.iban if self.data.payment and self.data.payment.iban else "")
        clean_iban = str(raw_iban).replace(" ", "").strip().upper()
        formatted_iban = " ".join([clean_iban[i:i+4] for i in range(0, len(clean_iban), 4)]) if clean_iban else ""

        bic = str(self.data.payment.bic if self.data.payment and self.data.payment.bic else "").replace(" ", "").strip().upper()

        c1 = []
        if self.data.seller.name:
            c1.append((self.data.seller.name, True))
        if self.data.seller.street:
            c1.append((self.data.seller.street, False))
        loc_s = f"{self.data.seller.zip_code} {self.data.seller.city}".strip() if (self.data.seller.zip_code or self.data.seller.city) else ""
        if loc_s:
            c1.append((loc_s, False))
        if bank_name or clean_iban:
            c1.append(("", False))
            if bank_name:
                bank_lbl = self.t.get('bank', 'Bankverbindung' if (getattr(self.data, 'lang', 'de') or 'de').lower() == 'de' else 'Bank')
                c1.append((f"{bank_lbl}: {bank_name}", True))
            if formatted_iban:
                c1.append((f"IBAN: {formatted_iban}", False))
            if bic:
                c1.append((f"BIC: {bic}", False))

        for t_text, bold in c1:
            if not t_text:
                y -= 2
                continue
            canvas.setFont('Helvetica-Bold' if bold else 'Helvetica', 6.2)
            canvas.setFillColor(colors.black)
            canvas.drawString(48, y, t_text)
            y -= 7.5

        # Column 2: Legal, Website & Registration Numbers
        y = 58
        c2 = []
        if self.data.seller.web:
            c2.append((self.data.seller.web, True))
            c2.append(("", False))
        if self.data.seller.name:
            c2.append((self.data.seller.name, True))
        addr_line = ", ".join(filter(None, [self.data.seller.street, f"{self.data.seller.zip_code} {self.data.seller.city}".strip()]))
        if addr_line:
            c2.append((addr_line, False))
        if self.data.seller.vat_id:
            c2.append((f"Ust-Id.Nr.: {self.data.seller.vat_id}", False))
        if self.data.seller.tax_number:
            c2.append((f"Steuernummer: {self.data.seller.tax_number}", False))

        for t_text, bold in c2:
            if not t_text:
                y -= 2
                continue
            if self.data.seller.web and t_text == self.data.seller.web:
                canvas.setFillColor(colors.HexColor('#0876b8'))
            else:
                canvas.setFillColor(colors.black)
            canvas.setFont('Helvetica-Bold' if bold else 'Helvetica', 6.5)
            canvas.drawString(210, y, t_text)
            y -= 8.5

        # Column 3: Contact Info
        y = 58
        canvas.setFillColor(colors.black)
        c3 = []
        if self.data.seller.email:
            c3.append((self.data.seller.email, True))
        if self.data.seller.phone:
            c3.append((self.data.seller.phone, True))

        for t_text, bold in c3:
            canvas.setFont('Helvetica-Bold' if bold else 'Helvetica', 6.5)
            canvas.drawString(475, y, t_text)
            y -= 8.5

        canvas.restoreState()

    def build_visual_pdf(self) -> bytes:
        buffer = io.BytesIO()

        # Frame: leftMargin=48 (clears 38pt sidebar), rightMargin=25, topMargin=20, bottomMargin=75
        frame = Frame(
            48, 75, 522, 746,
            leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0,
            id='normal'
        )

        doc = BaseDocTemplate(
            buffer,
            pagesize=A4,
            pageTemplates=[PageTemplate(id='DynamicInvoicePage', frames=frame, onPage=self._draw_page_decorations)]
        )

        styles = getSampleStyleSheet()
        normal = styles['Normal']

        label_bold = ParagraphStyle('LabelBold', parent=normal, fontSize=8, leading=10, fontName='Helvetica-Bold', textColor=colors.black)
        val_semibold = ParagraphStyle('ValSemi', parent=normal, fontSize=8, leading=10, fontName='Helvetica-Bold', textColor=colors.black)

        hdr_buyer = ParagraphStyle('HdrBuyer', parent=normal, fontSize=8.5, leading=12, fontName='Helvetica', textColor=colors.black)

        title_style = ParagraphStyle('TitleStyle', parent=normal, fontSize=13, leading=16, fontName='Helvetica-Bold', alignment=1, textColor=colors.black)
        inv_no_style = ParagraphStyle('InvNoStyle', parent=normal, fontSize=8.5, leading=11, fontName='Helvetica-Bold', textColor=colors.black)

        table_hdr = ParagraphStyle('TableHdr', parent=normal, fontSize=7.5, leading=9.5, fontName='Helvetica-Bold', alignment=1, textColor=colors.black)
        table_cell = ParagraphStyle('TableCell', parent=normal, fontSize=7.5, leading=9.5, fontName='Helvetica', textColor=colors.black)
        table_cell_bold = ParagraphStyle('TableCellBold', parent=normal, fontSize=7.5, leading=9.5, fontName='Helvetica-Bold', alignment=1, textColor=colors.black)
        table_cell_right = ParagraphStyle('TableCellRight', parent=normal, fontSize=7.5, leading=9.5, fontName='Helvetica-Bold', alignment=2, textColor=colors.black)

        terms_style = ParagraphStyle('TermsStyle', parent=normal, fontSize=7.5, leading=10.5, fontName='Helvetica', textColor=colors.black)

        story = []

        # 1. Header: Left Address & Invoice No, Right Logo & Customer Info Grid
        sender_elements = [self.data.seller.name, self.data.seller.street, f"{self.data.seller.zip_code} {self.data.seller.city}".strip()]
        sender_html = f"<u><b>{', '.join([s for s in sender_elements if s])}</b></u>"

        buyer_lines = []
        if self.data.buyer.name:
            buyer_lines.append(f"<b>{self.data.buyer.name}</b>")
        if self.data.buyer.street:
            buyer_lines.append(self.data.buyer.street)
        loc_b = ", ".join(filter(None, [self.data.buyer.zip_code, self.data.buyer.city, self.data.buyer.country]))
        if loc_b:
            buyer_lines.append(loc_b)

        left_content = f"{sender_html}<br/>" + "<br/>".join(buyer_lines) + f"<br/><br/><br/><b>{self.t['invoice_no_prefix']}: {self.data.invoice_number}</b>"
        left_header_p = Paragraph(left_content, hdr_buyer)

        # Right: Logo + Metadata Grid
        logo_path = os.path.join(settings.BASE_DIR, "media", "textiles.png")
        if not os.path.exists(logo_path):
            logo_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "media", "textiles.png")

        logo_flowable = None
        if os.path.exists(logo_path):
            logo_flowable = Image(logo_path, width=130, height=38)
        else:
            logo_flowable = Paragraph(f"<font color='#0876b8' size=14><b>{self.data.seller.name or 'INVOICE'}</b></font>", ParagraphStyle('HdrLogo', alignment=2))

        info_rows = []
        cust_code = self.data.customer_code or (self.data.buyer.code if self.data.buyer else "") or "-"
        info_rows.append((self.t['customer_code'], ":", cust_code))
        info_rows.append((self.t['shipment_no'], ":", getattr(self.data, 'shipment_no', None) or getattr(self.data, 'despatch_number', None) or "-"))
        if self.data.buyer.vat_id and self.data.buyer.vat_id != "-":
            info_rows.append((self.t['vat_id'], ":", self.data.buyer.vat_id))
        if self.data.invoice_date:
            date_fmt = self.data.invoice_date.strftime('%d.%m.%Y') if self.t['date'] == 'Datum' else self.data.invoice_date.strftime('%d-%m-%Y')
            info_rows.append((self.t['date'], ":", date_fmt))
        info_rows.append((self.t['confirmation_no'], ":", self.data.order_confirmation_no or "-"))
        info_rows.append((self.t['order_no'], ":", self.data.customer_order_no or "-"))

        meta_table_data = []
        for l, s, v in info_rows:
            meta_table_data.append([
                Paragraph(f"<b>{l}</b>", label_bold),
                Paragraph(s, label_bold),
                Paragraph(f"<b>{v}</b>", val_semibold)
            ])

        meta_table = Table(meta_table_data, colWidths=[115, 10, 140])
        meta_table.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 1),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 0),
        ]))

        right_box_table = Table([[logo_flowable], [meta_table]], colWidths=[265])
        right_box_table.setStyle(TableStyle([
            ('ALIGN', (0, 0), (0, 0), 'RIGHT'),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 0),
            ('TOPPADDING', (0, 0), (-1, -1), 0),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ]))

        header_table = Table([[left_header_p, right_box_table]], colWidths=[255, 267])
        header_table.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 0),
            ('TOPPADDING', (0, 0), (-1, -1), 0),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
        ]))
        story.append(header_table)
        story.append(Spacer(1, 14))

        # 2. Centered Document Title
        story.append(Paragraph(f"<b>{self.t['invoice_title']}</b>", title_style))
        story.append(Spacer(1, 10))

        # 3. 5-Column Products Table Matching Eurotextiles UI Design Layout
        table_headers = [
            Paragraph(f"<b>{self.t['s_no']}</b>", table_hdr),
            Paragraph(f"<b>{self.t['quantity']}</b>", table_hdr),
            Paragraph(f"<b>{self.t['description']}</b>", table_hdr),
            Paragraph(f"<b>{self.t['price']}</b>", table_hdr),
            Paragraph(f"<b>{self.t['total']}</b>", table_hdr),
        ]

        items_table_data = [table_headers]

        currency_symbol = "€" if (self.data.currency or "EUR").upper() in ("EUR", "EURO", "INR") else f" {self.data.currency}"

        if self.data.items:
            for item in self.data.items:
                qty_fmt = f"{item.quantity:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
                unit_lbl = getattr(item, 'unit_label', None)
                if unit_lbl:
                    unit_str = f" {unit_lbl}"
                elif item.unit and item.unit not in ('C62', 'H87'):
                    unit_str = f" {item.unit}"
                else:
                    unit_str = " Pcs"
                price_fmt = f"{item.unit_price:,.2f} {currency_symbol}".strip().replace(",", "X").replace(".", ",").replace("X", ".")
                total_fmt = f"{item.net_amount:,.2f} {currency_symbol}".strip().replace(",", "X").replace(".", ",").replace("X", ".")

                desc_parts = [f"<b>{item.description}</b>"]
                if item.material and item.material != "-" and item.material != item.description:
                    desc_parts.append(str(item.material).replace("\r\n", "<br/>").replace("\n", "<br/>"))
                if item.warp and item.warp != "-" and item.warp != item.material and item.warp != item.description:
                    desc_parts.append(str(item.warp).replace("\r\n", "<br/>").replace("\n", "<br/>"))

                desc_content = "<br/>".join(desc_parts)

                items_table_data.append([
                    Paragraph(str(item.line_id), table_cell_bold),
                    Paragraph(f"<b>{qty_fmt}{unit_str}</b>", table_cell_bold),
                    Paragraph(desc_content, table_cell),
                    Paragraph(price_fmt, table_cell_right),
                    Paragraph(total_fmt, table_cell_right),
                ])
        else:
            items_table_data.append([
                Paragraph(f"<i>{self.t.get('no_products', 'No products found in invoice.')}</i>", table_cell),
                "", "", "", ""
            ])

        # Summary Footers
        net_str = f"{self.data.totals.line_net_amount:,.2f} {currency_symbol}".strip().replace(",", "X").replace(".", ",").replace("X", ".")
        tax_val = getattr(self.data.totals, 'tax_amount', Decimal("0.00"))
        tax_str = f"{tax_val:,.2f} {currency_symbol}".strip().replace(",", "X").replace(".", ",").replace("X", ".")
        grand_str = f"{self.data.totals.grand_total:,.2f} {currency_symbol}".strip().replace(",", "X").replace(".", ",").replace("X", ".")

        items_table_data.append([
            Paragraph(f"<b>{self.t['net_value']}</b>", table_cell_bold),
            "", "", "",
            Paragraph(f"<b>{net_str}</b>", table_cell_right)
        ])

        if tax_val > Decimal("0.00"):
            rate_val = self.data.items[0].tax_rate if (self.data.items and hasattr(self.data.items[0], 'tax_rate')) else Decimal("19.00")
            rate_str = f"{rate_val:g}%"
            items_table_data.append([
                Paragraph(f"<b>{rate_str} {self.t['vat']}</b>", table_cell_bold),
                "", "", "",
                Paragraph(f"<b>{tax_str}</b>", table_cell_right)
            ])
        else:
            vat_label = self.t['vat'] if self.t['vat'].startswith("0%") else f"0% {self.t['vat']}"
            items_table_data.append([
                Paragraph(f"<b>{vat_label}</b> <font size=7>{self.t['tax_free']}</font>", table_cell_bold),
                "", "", "",
                Paragraph(f"0,00 {currency_symbol}".strip(), table_cell_right)
            ])

        items_table_data.append([
            Paragraph(f"<b>{self.t['grand_total']}</b>", table_cell_bold),
            "", "", "",
            Paragraph(f"<b>{grand_str}</b>", table_cell_right)
        ])

        # Widths: Pos=30, Qty=75, Desc=252, Price=80, Total=85 -> Total = 522 pt
        items_table = Table(items_table_data, colWidths=[30, 75, 252, 80, 85])
        t_style = [
            ('GRID', (0, 0), (-1, -1), 0.75, colors.black),
            ('BACKGROUND', (0, 0), (-1, 0), colors.white),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('ALIGN', (0, 0), (0, -1), 'CENTER'),
            ('ALIGN', (1, 0), (1, -1), 'CENTER'),
            ('TOPPADDING', (0, 0), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
            ('LEFTPADDING', (0, 0), (-1, -1), 4),
            ('RIGHTPADDING', (0, 0), (-1, -1), 4),
            ('SPAN', (0, -3), (3, -3)),
            ('SPAN', (0, -2), (3, -2)),
            ('SPAN', (0, -1), (3, -1)),
        ]
        if not self.data.items:
            t_style.append(('SPAN', (0, 1), (4, 1)))
            t_style.append(('ALIGN', (0, 1), (4, 1), 'CENTER'))
        items_table.setStyle(TableStyle(t_style))
        story.append(items_table)
        story.append(Spacer(1, 12))

        # 4. Terms Section
        terms_lines = []

        payment_text = self.data.payment_terms_text or (self.data.payment.payment_terms if self.data.payment else None)
        if payment_text:
            terms_lines.append(f"<b>{self.t['payment_terms']} :</b> {payment_text}")

        if self.data.delivery_terms_text:
            terms_lines.append(f"<b>{self.t['delivery_terms']}:</b> {self.data.delivery_terms_text}")

        terms_header_html = "<br/>".join(terms_lines)
        if terms_header_html:
            terms_header_html += "<br/><br/>"

        terms0_text = self.t.get('terms0', '')
        terms1_text = self.t.get('terms1', '')
        terms2_text = self.t.get('terms2', '')
        terms3_text = self.t.get('terms3', '')

        all_terms = [t for t in [terms0_text, terms1_text, terms2_text, terms3_text] if t]
        terms_body_html = "<br/><br/>".join(all_terms)

        terms_html = f"""
        {terms_header_html}
        {terms_body_html}
        """
        story.append(Paragraph(terms_html.strip(), terms_style))

        doc.build(story)
        pdf_bytes = buffer.getvalue()
        buffer.close()
        return pdf_bytes

    def generate_zugferd_pdf(self, xml_bytes: bytes) -> bytes:
        """
        Generates visual PDF matching Eurotextiles UI (German / English) and embeds ZUGFeRD XML using Factur-X library.
        Returns final PDF/A-3 bytes.
        """
        visual_pdf = self.build_visual_pdf()

        profile_level = self.data.profile.lower()
        if profile_level not in ['minimum', 'basicwl', 'basic', 'en16931', 'extended']:
            profile_level = 'en16931'

        final_pdf_bytes = facturx.generate_from_binary(
            visual_pdf,
            xml_bytes,
            flavor='factur-x',
            level=profile_level,
            afrelationship='alternative'
        )
        return final_pdf_bytes
