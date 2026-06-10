import sqlite3
import re

db_path = r"D:\Bonus_Tracker\instance\bonus_tracker.db"
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# Get all offers
cursor.execute("SELECT id, bank_name, product_name, notes, source_url FROM offers")
offers = cursor.fetchall()

referral_ids = set()

# Target IDs we explicitly determined to be referrals
explicit_referrals = {
    14,  # Affinity Federal Credit Union $100 Referral Bonus
    15,  # Charles Schwab Up To $500 Bonus (Referral program)
    17,  # Varo Money $150 Referral
    18,  # Lake Michigan Credit Union $100 Referral
    24,  # Raisin/Savebetter + Topcashback (referral)
    36,  # Grasshopper $200 Business Referral Bonus
    62,  # BECU $500 Bonus (Referral program)
    87,  # Pittsfield Coop Bank $500/$750 (Refer a Friend)
    123, # Freedom Credit Union $200 Referral Bonus
    138, # Orange County's Credit Union $100 Checking Bonus (referral)
    153, # Arapahoe Credit Union $200 Referral Bonus
    164, # DFCU Financial $100 Referral Bonus
    170, # Desert Financial Credit Union $100 Referral Bonus
    177, # Portland Federal Credit Union (PFCU) $100 referral
    178, # Verity Credit Union $100 Referral Bonus
    181, # USE Credit Union $100 Bonus (referral)
    185, # Financial Partners Credit Union $100 referral
    186, # Kohler Credit Union $100 Referral
    187, # Primeway Federal Credit Union $100 referral
    197  # Truity Credit Union $250 Referral
}

referral_ids.update(explicit_referrals)

# Run regex matching rules for safety and future compatibility
ref_pattern = re.compile(r'\b(referral|referrals|refer|refer-a-friend|referlive|ref)\b', re.IGNORECASE)

for o in offers:
    oid, bank, product, notes, url = o
    notes_str = notes or ""
    url_str = url or ""
    
    is_ref = False
    
    if ref_pattern.search(product):
        is_ref = True
    elif "referral" in url_str.lower() or "refer-a-friend" in url_str.lower() or "-refer/" in url_str.lower() or "sharing-referrals" in url_str.lower():
        is_ref = True
    elif "referral bonus" in notes_str.lower() or "refer-a-friend" in notes_str.lower() or "referlive" in notes_str.lower() or "refer a friend" in notes_str.lower() or "referral link" in notes_str.lower() or "referral code" in notes_str.lower():
        is_ref = True
    
    # Check for Schwab & LMCU specifically by URL or Notes patterns
    if "refer-prospect" in notes_str.lower() or "referafriend" in notes_str.lower() or "/refer" in notes_str.lower():
        is_ref = True

    # Exclusions
    if "Regions Bank" in bank and "400" in product:
        is_ref = False
    if "HSBC" in bank and "1500" in product:
        is_ref = False

    if is_ref:
        referral_ids.add(oid)

# Update database
print(f"Marking {len(referral_ids)} offers as referral bonuses in database...")

cursor.execute("UPDATE offers SET is_referral = 0") # reset first

for oid in sorted(referral_ids):
    cursor.execute("UPDATE offers SET is_referral = 1 WHERE id = ?", (oid,))
    cursor.execute("SELECT bank_name, product_name FROM offers WHERE id = ?", (oid,))
    row = cursor.fetchone()
    if row:
         print(f"  [REFERRAL] ID {oid}: {row[0]} — {row[1]}")

conn.commit()
conn.close()
print("Done!")
