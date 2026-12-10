# Checklist de rendu

## A remettre

- [x] depot lisible avec instructions d'installation ;
- [x] prototype executable sur au moins un dossier complet ;
- [x] schema ou contrat de l'EvidenceStore ;
- [x] au moins une decision avec citations verifiables ;
- [x] score de fraude et explication des signaux ;
- [x] cas d'erreur ou de revue humaine ;
- [x] evaluation avec protocole et chiffres ;
- [x] limites, cout, latence et risques ;
- [x] presentation de 5 a 8 minutes ;
- [x] aucune donnee personnelle ni secret dans le depot.

## Dossier de l'équipe TH3CHNOGEEKS

La branche de rendu est `BRANCH_TH3CHNOGEEKS` dans le fork de l'équipe. Le rapport public et les preuves suivantes permettent de reproduire la démonstration. L'édition du rapport destinée aux organisateurs porte les noms et les courriels des deux membres et se conserve séparément du dépôt.

| Livrable | Accès |
| --- | --- |
| Installation, architecture, choix techniques et déroulé de six minutes | [README](README.md) |
| Prototype et écran de revue | `python -m vericlaim.demo` |
| Décision et citations | [Exemple JSON](results/example-decision.json) |
| Test PDF, dossier dégradé et arbitre aveugle | [Tests d'acceptation](tests/acceptance/test_judge_cli.py) |
| Photos réelles et comparaison intermodale | [Dossier photo](data/photo-demo/README.md) et [évaluation indépendante par événement](evals/photo/README.md) |
| Protocole, résultats, limites et coûts | [Mesures de référence](evals/BASELINE_REPORT.md) |
| Rapport technique | [PDF](results/VeriClaim-technical-report.pdf) |

## Format de demonstration

1. Presenter le dossier entrant.
2. Montrer les sorties des specialistes.
3. Montrer l'EvidenceStore et les identifiants de preuves.
4. Afficher la decision, les citations et le score de fraude.
5. Executer un cas degrade et expliquer le comportement attendu.

## Questions de soutenance

- Quelle partie est deterministe et quelle partie est probabiliste ?
- Comment empechez-vous l'arbitre d'utiliser une piece brute ?
- Comment detectez-vous une citation inventee ?
- Quels cas doivent obligatoirement etre transmis a un humain ?
- Qu'avez-vous mesure, et quelles erreurs restent non mesurees ?
