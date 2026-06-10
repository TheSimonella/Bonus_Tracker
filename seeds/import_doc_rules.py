"""
Seed the database with parsed Doctor of Credit bank rules (DD methods and ChexSystems sensitivity).

Usage:
    python -m seeds.import_doc_rules
"""

import os
import re
from datetime import datetime
from app import create_app
from app.extensions import db
from app.models import Offer, BankRule

DD_PATH = r"C:\Users\salae\.gemini\antigravity\brain\a588f0e8-592c-4e4c-9fd5-bf2c6e06bef4\scratch\dd_methods_text.txt"
CHEX_PATH = r"C:\Users\salae\.gemini\antigravity\brain\a588f0e8-592c-4e4c-9fd5-bf2c6e06bef4\scratch\chex_sensitive_text.txt"

def load_dd_rules():
    if not os.path.exists(DD_PATH):
        print(f"Error: {DD_PATH} not found!")
        return {}
        
    with open(DD_PATH, "r", encoding="utf-8") as f:
        content = f.read()
        
    # Split by headings
    pattern = r"\n(#{2,3}\s+[^\n]+)"
    parts = re.split(pattern, content)
    
    sections = {}
    for i in range(1, len(parts), 2):
        header = parts[i].strip()
        body = parts[i+1].strip() if i+1 < len(parts) else ""
        
        bank_name = re.sub(r"^#{2,3}\s+", "", header).strip()
        if bank_name:
            sections[bank_name] = body
            
    return sections

def load_chex_rules():
    if not os.path.exists(CHEX_PATH):
        print(f"Error: {CHEX_PATH} not found!")
        return {}, []
        
    with open(CHEX_PATH, "r", encoding="utf-8") as f:
        content = f.read()
        
    # Find the sensitive and non-sensitive parts
    sensitive_part = ""
    non_sensitive_part = ""
    
    sensitive_match = re.search(r"## Banks/Credit Unions That Are Inquiry Sensitive", content)
    non_sensitive_match = re.search(r"## Banks/Credit Unions That Are( Aren’t|n’t) Inquiry Sensitive", content)
    
    if sensitive_match and non_sensitive_match:
        sensitive_part = content[sensitive_match.end():non_sensitive_match.start()]
        non_sensitive_part = content[non_sensitive_match.end():]
    elif sensitive_match:
        sensitive_part = content[sensitive_match.end():]
        
    def extract_subheadings(text):
        pattern = r"\n(#{3}\s+[^\n]+)"
        parts = re.split(pattern, text)
        sub_sections = {}
        for i in range(1, len(parts), 2):
            header = parts[i].strip()
            body = parts[i+1].strip() if i+1 < len(parts) else ""
            bank_name = re.sub(r"^#{3}\s+", "", header).strip()
            if bank_name:
                sub_sections[bank_name] = body
        return sub_sections
        
    sensitive_banks = extract_subheadings(sensitive_part)
    non_sensitive_banks = extract_subheadings(non_sensitive_part)
    
    return sensitive_banks, non_sensitive_banks

def clean_name(name):
    # Normalize name for comparison
    name = name.lower()
    # Remove common suffixes
    name = re.sub(r"\b(bank|credit union|federal credit union|fcu|cu|union|direct|savings|checking)\b", "", name)
    # Remove non-alphanumeric characters
    name = re.sub(r"[^a-z0-9]", "", name)
    return name.strip()

def tokenize(name):
    name = name.lower()
    name = re.sub(r"[^a-z0-9\s]", " ", name)
    words = name.split()
    stopwords = {"bank", "credit", "union", "federal", "fcu", "cu", "coop", "cooperative", "financial", "solutions", "direct", "savings", "checking", "of", "and", "the", "system", "systems", "trust", "nation", "national", "association", "usa", "us"}
    filtered = [w for w in words if w not in stopwords]
    return filtered

def match_score(tokens1, tokens2):
    if not tokens1 or not tokens2:
        return 0.0
    set1 = set(tokens1)
    set2 = set(tokens2)
    intersection = set1.intersection(set2)
    if not intersection:
        return 0.0
    union = set1.union(set2)
    return len(intersection) / len(union)

def find_best_db_match(name, db_banks):
    name_clean = clean_name(name)
    
    # Exact match on cleaned version
    for target in db_banks:
        if name_clean == clean_name(target):
            return target, 1.0
            
    # Token Jaccard match
    tokens = tokenize(name)
    best_target = None
    best_score = 0.0
    for target in db_banks:
        t_tokens = tokenize(target)
        score = match_score(tokens, t_tokens)
        if score > best_score:
            best_score = score
            best_target = target
            
    # Require score = 1.0 for perfect non-stopword match to avoid false positives
    if best_score >= 1.0:
        return best_target, best_score
        
    return None, 0.0

def import_rules():
    app = create_app()
    with app.app_context():
        # Load db bank names
        db_banks = [r[0] for r in db.session.query(Offer.bank_name).distinct().all()]
        print(f"Loaded {len(db_banks)} unique bank names from database.")
        
        # Load Doctor of Credit files
        dd_sections = load_dd_rules()
        sensitive_sections, non_sensitive_sections = load_chex_rules()
        
        print(f"Loaded {len(dd_sections)} direct deposit rules.")
        print(f"Loaded {len(sensitive_sections)} sensitive and {len(non_sensitive_sections)} non-sensitive ChexSystems rules.")
        
        # We will merge all bank rule items
        # Let's start with DD methods
        all_rules = {} # name -> {dd_raw, chex_raw, chex_is_sensitive}
        
        # Fill in DD methods
        for name, body in dd_sections.items():
            all_rules[name] = {
                "dd_raw": body,
                "chex_raw": None,
                "chex_is_sensitive": None
            }
            
        # Fill in/update from ChexSystems sensitive
        for name, body in sensitive_sections.items():
            # Check if this name matches an existing rule in all_rules using clean_name match first
            matched = False
            name_clean = clean_name(name)
            for existing_name in list(all_rules.keys()):
                if clean_name(existing_name) == name_clean:
                    all_rules[existing_name]["chex_raw"] = body
                    all_rules[existing_name]["chex_is_sensitive"] = True
                    matched = True
                    break
            if not matched:
                all_rules[name] = {
                    "dd_raw": None,
                    "chex_raw": body,
                    "chex_is_sensitive": True
                }
                
        # Fill in/update from ChexSystems non-sensitive
        for name, body in non_sensitive_sections.items():
            matched = False
            name_clean = clean_name(name)
            for existing_name in list(all_rules.keys()):
                if clean_name(existing_name) == name_clean:
                    all_rules[existing_name]["chex_raw"] = body
                    all_rules[existing_name]["chex_is_sensitive"] = False
                    matched = True
                    break
            if not matched:
                all_rules[name] = {
                    "dd_raw": None,
                    "chex_raw": body,
                    "chex_is_sensitive": False
                }
                
        print(f"Merged bank rules into {len(all_rules)} entries.")
        
        # Clear existing rules in DB
        db.session.query(BankRule).delete()
        print("Cleared existing bank_rules table.")
        
        # Match to database bank names and insert
        matched_count = 0
        unmatched_count = 0
        
        for rule_name, data in all_rules.items():
            # Match to DB
            db_name, score = find_best_db_match(rule_name, db_banks)
            
            final_name = db_name if db_name else rule_name
            if db_name:
                matched_count += 1
            else:
                unmatched_count += 1
                
            # Create rule
            rule = BankRule(
                bank_name=final_name,
                dd_methods_raw=data["dd_raw"],
                chex_sensitive_raw=data["chex_raw"],
                chex_is_sensitive=data["chex_is_sensitive"]
            )
            
            # Since BankRule.bank_name is unique, we must handle duplicate names.
            # (Duplicates can occur if two distinct DoC bank names match to the same DB bank name).
            existing_rule = db.session.query(BankRule).filter_by(bank_name=final_name).first()
            if existing_rule:
                # Merge them
                if data["dd_raw"]:
                    existing_rule.dd_methods_raw = (existing_rule.dd_methods_raw or "") + "\n\n" + data["dd_raw"]
                if data["chex_raw"]:
                    existing_rule.chex_sensitive_raw = (existing_rule.chex_sensitive_raw or "") + "\n\n" + data["chex_raw"]
                if data["chex_is_sensitive"] is not None:
                    existing_rule.chex_is_sensitive = data["chex_is_sensitive"]
            else:
                db.session.add(rule)
                
        db.session.commit()
        print(f"Successfully seeded bank rules. Matched: {matched_count}, Unmatched: {unmatched_count}")

if __name__ == "__main__":
    import_rules()
