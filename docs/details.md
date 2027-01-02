# Détails techniques

Cette page contient les commandes, les mesures complètes et mes choix pour chaque partie. Le résumé du projet est dans le [README](../README.md), et le code du schéma d'architecture dans [architecture.mmd](architecture.mmd).

Le CO2 vient d'éCO2mix, publié par RTE sous Licence Ouverte 2.0. Les voitures sont simulées. RTE corrige ses chiffres pendant des mois, donc relancer les mêmes commandes plus tard peut donner des résultats un peu différents.

## Récupérer le CO2

```
python -m ingestion fetch    # demander à l'API ce qui manque et écrire les fichiers bruts
python -m ingestion load     # charger les nouveaux fichiers dans PostgreSQL
```

L'API est gratuite et sans compte. Elle donne 100 lignes au maximum par appel, donc le programme demande les pages l'une après l'autre. En cas de panne passagère, il fait quatre essais, en attendant 2, 4 puis 8 secondes. Il ne réessaie pas une demande refusée parce qu'elle est fausse.

RTE publie trois sortes de chiffres. Le temps réel arrive tous les quarts d'heure, puis il est remplacé par des chiffres consolidés, et enfin par des chiffres définitifs. À chaque passage, le programme demande :

- les jours absents ou incomplets
- les trois derniers jours, que RTE corrige encore
- les jours consolidés devenus définitifs

Un fichier est écrit seulement si la réponse a changé. Relancer la même journée ne crée donc aucun doublon.

| Mesure | Résultat |
|---|---|
| Quarts d'heure utilisables, du 01/01 au 29/12/2026 | 34 840 |
| Premier téléchargement complet | environ 3 min 30 s |
| Rattrapage de 3 jours sans API (`python -m experiments.catchup`) | 4,7 s, 0 doublon, fichiers identiques à ceux d'un téléchargement sans panne |

Un vrai rattrapage a eu lieu le 31/12/2026, après une longue mise en veille du PC. Il a duré 84,7 s, bien plus que l'essai, pour 4 jours demandés. Je n'ai pas cherché pourquoi.

## Simuler les voitures

Chaque nuit a 200 voitures. Les réglages sont dans `config/charging.json`.

| Réglage | Valeur |
|---|---|
| Arrivée | entre 18 h et 20 h |
| Départ | entre 6 h 30 et 8 h |
| Besoin | entre 10 et 30 kWh |
| Puissance d'une borne | 7,4 kW |
| Puissance du site | 600 kW, donc 81 voitures au maximum en même temps |

Le hasard dépend seulement d'une graine fixe et de la date. La même nuit donne donc toujours les mêmes voitures.

## Transformer avec dbt

```
stg_eco2mix  >>  co2_quarter_hour  >>  co2_forecast      (le soir)
                                   >>  night_scenario  >>  daily_savings      (le matin)
```

`co2_quarter_hour` garde pour chaque quart d'heure le chiffre le plus fiable, c'est-à-dire le définitif, sinon le consolidé, sinon le temps réel. Les vraies données ont demandé quelques règles :

- Les chiffres consolidés et définitifs donnent le CO2 toutes les 30 minutes seulement. La valeur de 10:00 sert aussi pour 10:15, et une colonne le signale. Je n'ai pas fait de moyenne avec 10:30, pour ne pas inventer de valeur.
- Le 29/03/2026, RTE publie aussi l'heure qui n'existe pas, entre 02:00 et 02:45. Je garde la ligne dont l'heure écrite est la vraie heure de Paris.
- Une valeur absente reste absente.

Les 20 tests dbt vérifient par exemple que la prévision ne lit rien de mesuré après 17 h, qu'une voiture charge seulement quand elle est garée, que la puissance du site est respectée et que l'énergie est la même dans les trois cas.

## Calculer le planning

La prévision d'un quart d'heure est la moyenne du CO2 à la même heure de Paris sur les 14 jours précédents. Les voitures qui ont le moins de marge choisissent en premier, et chacune prend les quarts d'heure les plus bas où il reste de la puissance.

Au début, je pensais que cette règle, avec le vrai CO2, donnait le meilleur planning possible. Ce n'est pas le cas, avec 0,15 % d'écart au total et 1,23 % la pire nuit. La référence du README utilise donc un calcul exact (`planning/best.py`).

## Comparer à la réalité

```
python -m experiments.replay 2026-12-28 30   # rejouer 30 nuits jusqu'au 28/12/2026
```

Le rejeu publie chaque nuit comme si on était le soir même, puis compare avec le vrai CO2. Les 30 nuits durent 86 s.

| Mesure | Résultat |
|---|---|
| Énergie rechargée, identique dans les trois cas | 125 900 kWh |
| Recharges prêtes à l'heure | 6 000 sur 6 000 |
| Nuits pires que la recharge immédiate | 9 sur 30, avec 69,3 kg en plus |
| Meilleure nuit (12/12) | 143,5 kg en immédiat, 77,7 kg avec le planning, 45,8 % évités |
| Pire nuit en pourcentage (26/12) | 63,2 kg en immédiat, 72,1 kg avec le planning, 13,9 % en plus |

Le pourcentage total compare les kilos additionnés sur 30 nuits. Une moyenne des pourcentages donnerait autant de poids à une petite nuit qu'à une grosse.

Une nuit est comparée seulement si tout son vrai CO2 est connu. La nuit du 28/03, plus courte d'une heure, a été comparée et évite 24,7 %. La nuit du 24/10, plus longue d'une heure, a un planning mais pas de comparaison, parce que RTE n'a pas publié une heure de données.

## Orchestrer avec Airflow

```
docker compose --profile pipeline up -d --build --wait
```

L'interface est sur http://localhost:8081, accessible seulement depuis ce PC, sans mot de passe. Les deux pipelines sont en pause au départ. Les heures sont celles de Paris.

```
charging_plan, 17 h 05   fetch >> load >> simulate_cars >> forecast >> quality_check >> publish
charging_review, 9 h     fetch >> load >> real_co2 >> best_plan >> results
```

Le contrôle qualité bloque la publication dans quatre cas :

- il manque plus de 5 % des données des 14 derniers jours
- une valeur sort de l'intervalle de 1 à 300 g/kWh
- la dernière mesure a plus de 3 heures
- un quart d'heure de la nuit a moins de 10 valeurs passées

J'ai choisi ces limites moi-même. Depuis 2012, les valeurs de RTE vont de 5 à 141 g/kWh.

Un planning en direct est publié une seule fois, entre 17 h et 18 h. J'ai ajouté cette règle après avoir vu Airflow lancer à minuit le passage de 17 h 05, en retard.

| Passage | Résultat |
|---|---|
| Nuit du 28/12 rejouée | publiée |
| Nuit avec 33,3 % des données | bloquée par le contrôle qualité |
| API coupée | 5 essais ratés, alerte avec la vraie cause, rien de publié |
| API revenue | passage suivant réussi |
| 30/12/2026, PC en veille à 17 h 05 | relancé le lendemain à 15 h 39, bloqué car hors de l'horaire |
| 31/12/2026, en direct | publié à 17 h 05 pour 200 voitures, en 22 s |
| 01/01/2027, PC éteint à 17 h 05 | relancé après minuit, bloqué car hors de l'horaire |

Le bilan de la nuit du 31/12 devait partir à 9 h. Le PC était éteint, et Airflow l'a lancé tout seul au démarrage suivant, le 02/01/2027 à 1 h 04.

| Nuit du 31/12/2026, heure de Paris | CO2 prévu | CO2 réel |
|---|---|---|
| 18 h à 19 h | 25,3 g/kWh | 13,0 g/kWh |
| 20 h à 21 h | 25,0 g/kWh | 14,0 g/kWh |
| 22 h à 23 h | 22,4 g/kWh | 15,0 g/kWh |
| 0 h à 1 h | 20,2 g/kWh | 15,3 g/kWh |
| 3 h à 4 h | 17,9 g/kWh | 16,0 g/kWh |
| 6 h à 7 h | 19,9 g/kWh | 15,3 g/kWh |

Le planning a surtout chargé entre minuit et 7 h, alors que le début de soirée était plus propre. Il a émis 66,4 kg, contre 61,9 kg pour la recharge immédiate et 61,6 kg pour le meilleur planning possible, avec la même énergie (4 264 kWh) et 200 voitures prêtes sur 200.

Les alertes sont écrites dans `data/reports/alerts.jsonl`, avec leur cause.

Quand le PC sort de veille, les deux pipelines démarrent ensemble. Au début, ils pouvaient charger le même fichier en même temps, et une des deux tâches échouait avant de réussir au nouvel essai. J'ai donc mis toutes leurs tâches dans un pool Airflow à une place, créé au démarrage, pour qu'elles passent l'une après l'autre. En les lançant ensemble, `load` échouait dans 3 essais sur 3 sans le pool, et dans aucun des 2 essais avec le pool. En contrepartie, les deux passages durent un peu plus longtemps quand ils tombent en même temps.

## Faire le rapport Power BI

```
python -m powerbi 2026-11-29 2026-12-28
```

La commande écrit deux fichiers CSV dans `data/powerbi/`. Ils contiennent seulement des nombres entiers, parce qu'un Windows français peut mal lire un nombre avec un point. Les étapes dans Power BI Desktop sont dans [power-bi.md](power-bi.md). Le fichier `.pbix` n'est pas publié, parce qu'il peut contenir des chemins de mon PC.

## Refaire les calculs avec Athena

```
python -m cloud status            # plan du compte, fichiers et requêtes
python -m cloud publish --yes     # envoyer, construire avec dbt, comparer avec PostgreSQL
python -m cloud delete --yes      # supprimer le dossier et la base de ce projet
```

L'envoi a été fait le 30/12/2026, sur un compte AWS en plan gratuit, à Stockholm (`eu-north-1`). Il réutilise le bucket privé et le groupe Athena de mon premier projet, avec un dossier et une base séparés.

Le dossier du projet contient les fichiers bruts de RTE (`raw`), les tables copiées depuis PostgreSQL (`loaded`) et les tables construites par dbt (`dbt`).

![Les dossiers dbt, loaded et raw du projet dans S3](captures/s3-dossiers.png)

| Table | Lignes | Valeurs comparées | Écarts |
|---|---|---|---|
| `co2_quarter_hour` | 34 840 | 209 040 | 0 |
| `co2_forecast` | 1 792 | 8 960 | 0 |
| `night_scenario` | 90 | 720 | 0 |
| `daily_savings` | 30 | 360 | 0 |

La comparaison est exacte, sans tolérance. Pour y arriver, les divisions se font en `double`, parce que PostgreSQL et Athena n'arrondissent pas de la même façon les divisions décimales.

Cette requête additionne les 30 nuits dans Athena.

![Requête SQL sur la table daily_savings dans l'éditeur Athena](captures/athena-requete.png)

Elle retrouve les totaux du README, avec 604,3 kg évités, en 431 ms.

![Résultat de la requête avec 30 nuits, 4773.6 kg en immédiat, 4169.3 kg avec le planning et 604.3 kg évités](captures/athena-resultat.png)

Les fichiers envoyés font 3,5 Mo. Les requêtes ont lu 8,5 Mo en tout, pour un coût estimé à moins de 0,01 $, pris sur les crédits. Rien n'a été facturé. Le programme s'arrête si le compte n'est pas en plan gratuit actif, et chaque requête est limitée à 10 Mo.

## Tests automatiques

```
python -m pytest
```

| Groupe | Ce qu'il vérifie | Tests |
|---|---|---|
| API, heures et planning | appels à l'API avec un faux serveur RTE, changements d'heure, calcul du planning, code AWS sans connexion | 30 |
| Entrepôt | dbt, contrôle qualité et publication sur un vrai PostgreSQL, dans des bases temporaires | 10 |

GitHub Actions lance les deux groupes en parallèle (`.github/workflows/tests.yml`). Le mot de passe de la base est tiré au hasard à chaque lancement. Le pipeline Airflow complet n'est pas lancé par GitHub Actions, il a été testé en local.
