"""Generates app/data/demo_products.json: SYNTHETIC products (fictional brands, invented reviews)
so the app runs end-to-end offline. Not real products; swap in thebeautyapi/beautyproducts via GLOWGUARD_SOURCE=hf."""
import json, random
from pathlib import Path

random.seed(595)
BRANDS = ["Lumera", "Verdane", "Solis Lab", "Aquila", "Petalcraft", "Northfield Skin"]
BASE = "Aqua, Glycerin, "
A = [  # (category, label, ingredients, skin_types, price_lo, price_hi, description)
 ("Cleanser", "Gentle Ceramide Cleanser", BASE+"Cocamidopropyl Betaine, Ceramide NP, Ceramide AP, Ceramide EOP, Sodium Hyaluronate, Phenoxyethanol", ["dry","sensitive","normal"], 9, 22, "Low-foam cleanser that supports the skin barrier with ceramides."),
 ("Cleanser", "Clear Foaming Cleanser", BASE+"Sodium Cocoyl Isethionate, Salicylic Acid 0.5%, Zinc PCA, Phenoxyethanol", ["oily","combination"], 8, 18, "Foaming cleanser with salicylic acid to help clear oily, blemish-prone skin."),
 ("Serum", "Hydra Hyaluronic Serum", BASE+"Sodium Hyaluronate, Hydrolyzed Hyaluronic Acid, Panthenol, Phenoxyethanol", [], 10, 28, "Lightweight hydrating serum with multiple weights of hyaluronic acid."),
 ("Serum", "Clarity Niacinamide Serum", BASE+"Niacinamide 10%, Zinc PCA, Propanediol, Phenoxyethanol", ["oily","combination","normal"], 8, 24, "Niacinamide serum to help with the look of pores, oil, and uneven tone."),
 ("Serum", "Bright Vitamin C Serum", BASE+"L-Ascorbic Acid 15%, Ferulic Acid, Tocopherol, Propanediol", ["normal","oily","combination"], 18, 55, "Vitamin C antioxidant serum for dullness and dark spots."),
 ("Serum", "Renew Retinol Serum", "Squalane, Caprylic/Capric Triglyceride, Retinol 0.3%, Tocopherol, Bisabolol", ["normal","oily","combination"], 14, 48, "Night serum with retinol for fine lines and texture."),
 ("Toner", "Glow Glycolic Toner", BASE+"Glycolic Acid 7%, Sodium Hydroxide, Aloe Barbadensis Leaf Juice, Fragrance", ["oily","normal"], 12, 34, "Exfoliating toner with glycolic acid for dullness and rough texture."),
 ("Exfoliant", "Pore BHA Liquid", BASE+"Salicylic Acid 2%, Butylene Glycol, Green Tea Leaf Extract, Sodium Hydroxide", ["oily","combination"], 14, 36, "Leave-on salicylic acid exfoliant for clogged pores and breakouts."),
 ("Treatment", "Spot Benzoyl Peroxide Gel", BASE+"Benzoyl Peroxide 5%, Carbomer, Sodium Hydroxide", ["oily"], 7, 16, "Targeted benzoyl peroxide gel for breakouts."),
 ("Moisturizer", "Barrier Repair Cream", BASE+"Ceramide NP, Ceramide AP, Ceramide EOP, Sodium Hyaluronate, Cholesterol, Shea Butter, Phenoxyethanol", ["dry","sensitive"], 12, 30, "Rich fragrance-free cream with ceramides for dry, sensitive skin."),
 ("Moisturizer", "Oil-Free Gel Moisturizer", BASE+"Sodium Hyaluronate, Dimethicone, Niacinamide 2%, Phenoxyethanol", ["oily","combination"], 9, 26, "Lightweight gel moisturizer for oily and combination skin."),
 ("Sunscreen", "Mineral Daily SPF 30", "Zinc Oxide 18%, Caprylic/Capric Triglyceride, Squalane, Tocopherol", ["sensitive","normal","dry"], 14, 38, "Mineral sunscreen with zinc oxide, free of chemical filters."),
 ("Sunscreen", "Sheer Fluid SPF 50", "Aqua, Avobenzone, Octocrylene, Homosalate, Octisalate, Niacinamide, Phenoxyethanol", ["normal","oily","combination"], 12, 32, "Sheer chemical sunscreen with a lightweight finish."),
 ("Moisturizer", "Peptide Firming Cream", BASE+"Palmitoyl Tripeptide-1, Palmitoyl Tetrapeptide-7, Copper Tripeptide-1, Shea Butter, Phenoxyethanol", ["dry","normal"], 20, 60, "Peptide cream aimed at fine lines and firmness."),
 ("Moisturizer", "Calm Soothing Cream", BASE+"Centella Asiatica Extract, Panthenol, Ceramide NP, Allantoin, Phenoxyethanol", ["sensitive"], 11, 28, "Soothing fragrance-free cream for redness-prone, sensitive skin."),
 ("Moisturizer", "Rose Day Cream", BASE+"Shea Butter, Glyceryl Stearate, Fragrance, Linalool, Geraniol, Phenoxyethanol", ["normal"], 10, 25, "Lightly scented day cream for normal skin."),
]
TEXTS = ["Works well for me.", "Noticed a difference after a few weeks.", "Felt a bit irritating at first.", "Nice texture, would repurchase.", "Not for me.", "Gentle and easy to use."]
products=[]
pid=0
for cat,label,ing,sts,plo,phi,desc in A:
    for v in range(3):
        brand=BRANDS[(pid+v*2)%len(BRANDS)]
        price=round(random.uniform(plo,phi),2)
        reviews=[]
        for _ in range(7):
            rt=random.choice(["oily","dry","combination","normal","sensitive"])
            base=3.6 if (not sts or rt in sts) else 2.6
            rating=max(1,min(5,round(random.gauss(base,0.7))))
            reviews.append({"skin_type":rt,"rating":rating,"text":random.choice(TEXTS)})
        products.append({"id":f"demo-{pid:03d}","name":label if v==0 else f"{label} ({['Original','Travel','Plus'][v]})","brand":brand,"price":price,
            "category":cat,"description":desc,"ingredients_raw":[x.strip() for x in ing.split(",")],"skin_types":sts,
            "rating":round(sum(r['rating'] for r in reviews)/len(reviews),2),"reviews":reviews,"synthetic":True})
        pid+=1
out=Path(__file__).resolve().parents[1]/"app"/"data"/"demo_products.json"
out.write_text(json.dumps(products,indent=1))
print(len(products),"products ->",out)
