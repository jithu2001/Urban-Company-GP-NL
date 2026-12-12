"""Map free-text service labels from the model onto Urban Company's service lines.

Done in code, not in the extraction prompt, so cached analyses stay valid.
Labels that match no service line (e.g. "unspecified services") are dropped.
"""
import re

SERVICE_CATEGORIES = [
    "Women's Beauty & Salon", "Men's Salon & Grooming", 'Spa & Massage', 'Home Deep Cleaning',
    'Upholstery & Mattress Cleaning', 'Pest Control', 'Appliance Repair & Servicing',
    'Handyman Services', 'Painting & Waterproofing', 'Wall Décor & Panels']
WOMEN, MEN, SPA, CLEAN, UPHOLSTERY, PEST, APPLIANCE, HANDYMAN, PAINT, DECOR = SERVICE_CATEGORIES

RULES = [
    (MEN, r"\b(men|mens|men's|male|gents?|barber|beard|shav\w*)\b"),
    (WOMEN, r'\b(women|womens|women\'s|ladies|female|facial|wax\w*|threading|manicure|pedicure|make ?up|bridal|mehe?ndi)\b'),
    (SPA, r'\b(spa|massage\w*)\b'),
    (UPHOLSTERY, r'\b(sofa|upholster\w*|mattress\w*|carpet\w*|curtain\w*)\b'),
    (PEST, r'\b(pest|termite\w*|cockroach\w*|bed ?bugs?|mosquito\w*|rodents?)\b'),
    (APPLIANCE, r'\b(ac|a\.c\.|aircon|air ?condition\w*|filter change|appliances?|washing machine|fridge|refrigerator|tv|television|microwave|geyser|water purifier|ro|chimney|cooler|inverter)\b'),
    (HANDYMAN, r'\b(plumb\w*|electric\w*|carpent\w*|handyman|tap|drill\w*|furniture|door|switch\w*|fan install\w*)\b'),
    (DECOR, r'\b(wall ?d[eé]cor|panel\w*|wallpaper\w*)\b'),
    (PAINT, r'\b(paint\w*|waterproof\w*|seepage|damp\w*)\b'),
]
SALON = r'\b(salon|hair\w*|beauty|parlou?r|grooming)\b'
MEN_CUE = r"\b(men|men's|male|gents?|beard|my husband|i'm a guy|bro)\b"

def canonical_services(labels, text=''):
    """Return the UC service lines named by `labels`, in catalogue order.
    `text` (the review) only breaks a tie: a bare "salon" is Men's when the review reads as from a man."""
    if isinstance(labels, str): labels = labels.split(';')
    found = set()
    for label in labels or []:
        label = str(label).casefold().replace('_', ' ')
        hits = {name for name, pattern in RULES if re.search(pattern, label)}
        if not hits and re.search(r'\b(clean\w*|kitchen|bathroom)\b', label): hits = {CLEAN}  # "AC cleaning"/"sofa cleaning" stay with their specialist line
        if not hits & {MEN, WOMEN} and re.search(SALON, label):
            hits.add(MEN if re.search(MEN_CUE, str(text).casefold()) else WOMEN)
        found |= hits
    return [name for name in SERVICE_CATEGORIES if name in found]
