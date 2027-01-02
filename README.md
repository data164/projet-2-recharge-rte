# Pipeline quotidien de données énergie : recharger 200 voitures quand l'électricité émet le moins de CO2

*Un pipeline quotidien, de l'API de RTE au rapport Power BI*

Une voiture électrique branchée le soir se recharge tout de suite, même si l'électricité émet moins de CO2 quelques heures plus tard. Ce projet publie chaque soir un planning de recharge, puis mesure le lendemain le CO2 évité, avec les chiffres de RTE. Les données de CO2 sont réelles et viennent d'[éCO2mix](https://odre.opendatasoft.com/explore/dataset/eco2mix-national-tr/), publié par RTE. Les voitures sont simulées.

En bref, sur 30 nuits rejouées, le planning évite **604 kg** de CO2, soit **12,7 %**. Il fait moins bien que la recharge immédiate pendant **9 nuits sur 30**, et ces nuits sont comptées dans le résultat.

Disjonova, l'entreprise de ce projet, est fictive.

## Problème

Les 200 voitures de Disjonova arrivent entre 18 h et 20 h et repartent entre 6 h 30 et 8 h. Elles se rechargent dès qu'elles sont branchées, alors qu'elles restent garées toute la nuit. En décembre, l'électricité émettait en moyenne 40,6 g de CO2 par kWh à 19 h, contre 31,7 g à 3 h.

## Objectif

Je voulais publier un planning chaque soir avant l'arrivée des voitures, et mesurer le lendemain le CO2 évité avec les vrais chiffres.

## Architecture

<img src="docs/captures/architecture.png" width="600" alt="Schéma du pipeline. À 17 h 05, Airflow lance cinq étapes. Il récupère le vrai CO2 avec l'API éCO2mix de RTE et le range dans des fichiers bruts puis dans PostgreSQL, simule les voitures, calcule la prévision avec dbt, contrôle la qualité, puis publie le planning des 200 voitures. Si le contrôle est mauvais, la publication est bloquée et une alerte est écrite dans un fichier. Le lendemain à 9 h, Airflow récupère le vrai CO2 de la nuit et calcule le CO2 évité avec dbt. Les résultats sont exportés à la main vers Power BI, et les données sont envoyées à la main vers S3 et Athena.">

La prévision est la moyenne du CO2 à la même heure sur les 14 jours précédents. Chaque voiture prend ensuite les quarts d'heure les plus bas pendant qu'elle est garée, sans dépasser la puissance du site. J'ai choisi une règle simple plutôt que du machine learning, parce que le sujet du projet est le pipeline. Je l'ai fixée avant la première mesure et je ne l'ai pas ajustée ensuite.

J'ai choisi dbt parce que les transformations restent du SQL, avec des tests à côté. Les mêmes modèles tournent chaque jour sur PostgreSQL, en local, et à la main sur Athena, pour économiser les crédits AWS. Il faut seulement gérer quelques différences entre les deux moteurs.

J'ai aussi choisi de garder chaque réponse de l'API dans un fichier qui ne change jamais, parce que RTE corrige ses chiffres après coup. Je peux ainsi tout recalculer, mais il y a plusieurs versions d'une même journée et dbt doit prendre la plus fiable.

## Fiabilité

Le programme compare ses fichiers au calendrier et demande seulement les jours qui manquent. Après une coupure de l'API de 3 jours, simulée, il a tout rattrapé en 4,7 s, sans doublon. Il a aussi servi pour de vrai, quand mon PC est resté en veille plus d'une journée.

Avant de publier, un contrôle vérifie que les données sont complètes, récentes et plausibles. Sinon rien n'est publié, et les voitures se rechargent dès leur arrivée, comme avant. Ce blocage a été testé avec une nuit où il manquait les deux tiers des données.

Toutes les heures sont stockées en UTC, parce qu'une nuit dure 13 ou 15 heures quand l'heure change. Les deux changements d'heure de 2026 ont été testés avec les vraies données.

GitHub Actions lance 40 tests à chaque push. En plus, 20 tests dbt vérifient les données à chaque passage du matin.

Voici les sept premiers passages du planning dans Airflow.

![Grille Airflow de charging_plan avec trois passages réussis et quatre échecs. Le dernier est le premier planning publié en direct](docs/captures/airflow-grille.png)

Aucun passage rouge n'a publié de planning : le contrôle qualité a bloqué deux fois parce qu'il manquait des données, et une fois l'API avait été coupée exprès pour le test. L'avant-dernier est le passage du 30/12, lancé en retard au réveil du PC : `fetch` a attendu 10 minutes avant son second essai, puis `publish` a refusé de publier avant 17 h.

## Résultats

| 30 nuits, du 29/11 au 28/12/2026 | CO2 émis | CO2 évité |
|---|---|---|
| Recharge immédiate | 4 773,6 kg | |
| Notre planning | 4 169,3 kg | 604,3 kg (12,7 %) |
| Meilleur planning possible | 4 018,6 kg | 755,0 kg (15,8 %) |

Les trois cas ont les mêmes voitures, la même énergie et la même limite de puissance. Le meilleur planning possible connaît le CO2 à l'avance et sert seulement de référence. Les 6 000 recharges sont toutes terminées avant le départ.

![Rapport Power BI avec le CO2 évité au total, le CO2 évité chaque nuit et le nombre de voitures en charge selon l'heure](docs/captures/powerbi.png)

Les 9 mauvaises nuits ont coûté 69,3 kg, déjà déduits des 604,3 kg. Ces nuits-là, le CO2 du soir était presque aussi bas que celui de la nuit, et même le meilleur planning n'aurait évité que 0,2 à 1,8 kg.

Ces 30 nuits ont été rejouées, en utilisant pour chaque soir seulement les mesures d'avant 17 h.

### La première nuit en direct

Le premier planning en direct est sorti le 31/12/2026 à 17 h 05, en 22 secondes. Le résultat est mauvais : il a émis 4,5 kg de CO2 de plus que la recharge immédiate, soit 7,3 %. Cette nuit n'est pas comptée dans les 30 nuits rejouées.

| Nuit du 31/12/2026, en direct | CO2 émis |
|---|---|
| Recharge immédiate | 61,9 kg |
| Notre planning | 66,4 kg |
| Meilleur planning possible | 61,6 kg |

La prévision annonçait une nuit plus propre que le soir, comme les 14 jours d'avant. En réalité, le CO2 était déjà très bas dès 18 h, entre 13 et 15 g par kWh jusqu'à 22 h, puis un peu plus haut pendant la nuit, entre 15 et 16 g. Attendre ne servait donc à rien, et même le meilleur planning n'aurait évité que 0,3 kg. Une seule nuit ne suffit pas pour juger la méthode, et je ne l'ai pas changée.

Dans AWS, dbt a construit les mêmes tables avec Athena. Les 219 080 valeurs comparées sont identiques à celles de PostgreSQL, et les captures sont dans [docs/details.md](docs/details.md#refaire-les-calculs-avec-athena). Le projet a coûté 0 €, car tout tourne en local, sauf S3 et Athena, utilisés avec les crédits du plan gratuit.

## Limites

- Les voitures sont simulées, avec des habitudes très régulières.
- Les 30 nuits sont un rejeu, avec des chiffres que RTE a pu corriger depuis. Un seul planning a été publié en direct pour l'instant, et RTE peut encore corriger les chiffres de cette nuit.
- J'utilise le CO2 moyen de la production française. L'effet exact de 200 voitures en plus est différent et plus difficile à connaître.
- Un mois de décembre ne dit rien de l'été.
- Airflow tourne sur mon PC. S'il est en veille à 17 h 05, le planning du soir n'est pas publié. C'est arrivé le 30/12/2026 et le 01/01/2027.

## Améliorations

- Garder la recharge immédiate quand le gain prévu est trop faible.
- Installer Airflow sur un serveur allumé en permanence.
- Envoyer les alertes par e-mail ou par messagerie, au lieu de les écrire dans un fichier.

## Lancer le projet

Il faut Docker et Python 3.12. Copier `.env.example` vers `.env` et y choisir un mot de passe, puis :

```
pip install -r requirements-dev.txt
docker compose --profile pipeline up -d --build --wait   # PostgreSQL et Airflow
python -m ingestion fetch                                # le CO2 depuis janvier 2026, environ 4 minutes
python -m ingestion load
python -m experiments.replay 2026-12-28 30               # rejouer les 30 nuits
```

Ouvrir ensuite http://localhost:8081 et activer `charging_plan` et `charging_review`.

Toutes les commandes et les mesures complètes sont dans [docs/details.md](docs/details.md).

## Technologies

Python, SQL, dbt, PostgreSQL, Airflow, Docker, S3, Athena, Power BI, GitHub Actions.

Données de CO2 : RTE, éCO2mix, sous Licence Ouverte 2.0.
