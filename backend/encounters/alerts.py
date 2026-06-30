"""Alertes de prescription (approche par règles — Sprint 4).

À enrichir avec une base médicaments libre (ex: RxNorm) pour les interactions.
"""

# Liste minimale d'interactions médicamenteuses (exemples à étendre).
KNOWN_INTERACTIONS = {
    ("warfarine", "aspirine"): "Risque hémorragique accru",
    ("metronidazole", "alcool"): "Effet antabuse",
}


def check_prescription_alerts(patient, medication):
    """Retourne une liste d'alertes pour un médicament prescrit à un patient."""
    alerts = []
    med = (medication or "").strip().lower()

    # 1) Allergie connue
    for allergy in patient.allergies.all():
        if allergy.substance and allergy.substance.lower() in med:
            alerts.append(
                {"type": "ALLERGY", "message": f"Allergie connue : {allergy.substance}"}
            )

    # 2) Interaction avec un traitement en cours (à implémenter)
    # TODO: récupérer les médicaments en cours du patient via ses consultations
    #       et comparer chaque paire à KNOWN_INTERACTIONS.

    # 3) Doublon (même molécule déjà prescrite récemment) — à implémenter.
    return alerts
