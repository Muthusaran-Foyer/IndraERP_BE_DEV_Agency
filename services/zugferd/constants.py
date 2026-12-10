"""
ZUGFeRD Constants and Invoice Type Definitions.
"""

INVOICE_TYPE_CHOICES = []

# UN/ECE Rec 20 Units of Measure mapping helpers
UOM_UNECE_MAPPING = {
    'PCS': 'C62',
    'PC': 'C62',
    'PIECE': 'C62',
    'PIECES': 'C62',
    'STK': 'C62',
    'STUECK': 'C62',
    'UNIT': 'C62',
    'UNITS': 'C62',
    'EA': 'C62',
    'METER': 'MTR',
    'METERS': 'MTR',
    'MTR': 'MTR',
    'M': 'MTR',
    'KG': 'KGM',
    'KGS': 'KGM',
    'KILOGRAM': 'KGM',
    'KILOGRAMS': 'KGM',
    'KGM': 'KGM',
    'LITER': 'LTR',
    'LITERS': 'LTR',
    'LTR': 'LTR',
    'L': 'LTR',
    'HOUR': 'HUR',
    'HOURS': 'HUR',
    'HR': 'HUR',
    'HUR': 'HUR',
    'DAY': 'DAY',
    'DAYS': 'DAY',
    'BOX': 'BX',
    'PACK': 'PK',
    'PACKAGE': 'PK',
}

def map_uom_to_unece(uom_str: str) -> str:
    """
    Maps an arbitrary UOM string to UN/ECE Rec 20 code.
    Defaults to 'C62' (One/Piece/Item) if unmapped.
    """
    if not uom_str:
        return 'C62'
    clean = str(uom_str).strip().upper().replace('.', '')
    return UOM_UNECE_MAPPING.get(clean, 'C62')
