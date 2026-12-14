"""Generate 500 demo tenders (is_demo=True) for development/testing.

Usage:
    cd backend
    DATABASE_URL=... python scripts/seed_demo_tenders.py [--count 500]

Demo rows are clearly labeled (is_demo=True) and MUST NOT be used in
production data (section 2.2).
"""

import argparse
import random
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import SessionLocal  # noqa: E402
from app.models.tender import Tender  # noqa: E402

BUYERS = [
    "Ministère de la Santé",
    "Ministère de l'Éducation Nationale",
    "ONCF",
    "CDG",
    "Région Casablanca-Settat",
    "Région Marrakech-Safi",
    "Région Rabat-Salé-Kénitra",
    "ONEE",
    "ONA",
    "Société Nationale d'Électricité",
    "Ministère des Travaux Publics",
    "Université Mohammed V",
    "Hôpital Ibn Sina",
    "Groupement Sanitaire Territorial",
    "Commune de Casablanca",
    "Préfecture d'Agadir",
    "SONACOS",
    "Marjane Holding",
    "OCP Group",
    "Cosumar",
]

REGIONS = [
    "Casablanca-Settat", "Rabat-Salé-Kénitra", "Marrakech-Safi",
    "Fès-Meknès", "Tanger-Tétouan-Al Hoceïma", "Souss-Massa",
    "Drâa-Tafilalet", "Béni Mellal-Khénifra", "L'Oriental",
]

CITIES = [
    "Casablanca", "Rabat", "Marrakech", "Fès", "Tanger", "Agadir",
    "Meknès", "Oujda", "Kénitra", "Tétouan", "Safi", "El Jadida",
]

NATURES = ["travaux", "fournitures", "services"]
PROCEDURES = [
    "appel_d_offres_ouvert", "appel_d_offres_rest_reint",
    "concours", "marche_negocie", "consultation",
]

OBJECTS = [
    "Fourniture et installation de matériel informatique",
    "Travaux de maintenance et rénovation de locaux administratifs",
    "Prestation de nettoyage et entretien de bâtiments",
    "Acquisition de véhicules utilitaires",
    "Études techniques et supervision de chantier",
    "Fourniture de matériel de bureau et consommables",
    "Maintenance préventive et corrective d'équipements",
    "Travaux de voirie et d'assainissement",
    "Prestation de traiteur et organisation d'événements",
    "Fourniture de produits pharmaceutiques",
    "Conception et développement d'applications web",
    "Travaux d'électricité et climatisation",
    "Prestation de gardiennage et surveillance",
    "Fourniture de matériel de laboratoire",
    "Étude d'impact environnemental",
    "Travaux de construction de hangars industriels",
    "Maintenance de systèmes de vidéosurveillance",
    "Fourniture de kits solaires et onduleurs",
    "Prestation d'assurance et courtage",
    "Travaux de peinture et façade",
]

AMOUNTS = [50_000, 150_000, 400_000, 900_000, 2_000_000, 5_000_000, 15_000_000, 40_000_000]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=500)
    args = parser.parse_args()

    rng = random.Random(42)
    db = SessionLocal()
    now = datetime.now(UTC)
    created = 0

    for i in range(args.count):
        buyer = rng.choice(BUYERS)
        deadline = now + timedelta(days=rng.randint(-60, 180))
        pub = deadline - timedelta(days=rng.randint(20, 60))
        amount = rng.choice(AMOUNTS) * rng.randint(1, 5)
        tenders_row = Tender(
            reference=f"AO-{2025 + (i % 2)}-{10000 + i:05d}",
            object=rng.choice(OBJECTS),
            buyer_name=buyer,
            procedure_type=rng.choice(PROCEDURES),
            nature=rng.choice(NATURES),
            execution_location=rng.choice(CITIES),
            region=rng.choice(REGIONS),
            city=rng.choice(CITIES),
            publication_date=pub.date(),
            deadline=deadline,
            estimated_amount=amount,
            provisional_guarantee=amount // 100,
            status="open" if deadline > now else "closed",
            documents_meta=["CPS", "BPU", "RC"],
            is_demo=True,
            dedupe_key=f"demo-{i:05d}",
        )
        db.add(tenders_row)
        created += 1
        if created % 100 == 0:
            db.commit()
            print(f"{created} tenders inserted...")

    db.commit()
    print(f"Done: {created} demo tenders (is_demo=True)")
    db.close()


if __name__ == "__main__":
    main()
