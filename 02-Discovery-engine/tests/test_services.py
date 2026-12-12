from engine.services import SERVICE_CATEGORIES, canonical_services as c

def test_catalogue_names_are_stable():
    for name in SERVICE_CATEGORIES: assert c([name])==[name]

def test_free_text_labels_map_to_uc_lines():
    assert c(['AC servicing','TV repair','refrigerator repair'])==['Appliance Repair & Servicing']
    assert c(['bathroom cleaning','fan cleaning'])==['Home Deep Cleaning']
    assert c(['sofa cleaning'])==['Upholstery & Mattress Cleaning']
    assert c(['plumbing','carpentry'])==['Handyman Services']
    assert c(['massage'])==['Spa & Massage']
    assert c('pest control; unknown')==['Pest Control']
    assert c(['unspecified household services','InstaHelp'])==[]

def test_bare_salon_uses_review_for_gender():
    assert c(['salon'])==["Women's Beauty & Salon"]
    assert c(['salon'],'Got my beard trimmed, the barber was late')==["Men's Salon & Grooming"]
    assert c(['haircut'],'The men\'s haircut was fine')==["Men's Salon & Grooming"]

def test_labels_seen_in_real_runs():
    assert c(['aircon chemical wash and servicing','Filter change'])==['Appliance Repair & Servicing']
    assert c(['kitchen'])==['Home Deep Cleaning']
    assert c(['intercity cab','household services','Urban Company'])==[]
