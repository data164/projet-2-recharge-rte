# Construire la page Power BI

Une seule page, deux fichiers, environ 20 minutes. Il faut seulement Power BI Desktop, sans compte ni licence. Les noms des boutons peuvent changer un peu selon la version.

Les fichiers sont écrits par cette commande, dans `data/powerbi/` :

```
python -m powerbi 2026-11-29 2026-12-28
```

`nuits.csv` a une ligne par nuit, `quarts_heure.csv` une ligne par quart d'heure. Ils ne contiennent que des nombres entiers (des grammes), pour éviter les erreurs entre le point et la virgule.

## 1. Charger les deux fichiers

1. Ouvrir Power BI Desktop et cliquer sur **Rapport vide**. S'il propose de se connecter, fermer la fenêtre.
2. Onglet **Accueil**, cliquer sur la petite flèche sous **Obtenir les données**, puis sur **Texte/CSV**.
3. Choisir `nuits.csv`, puis **Ouvrir**. Un aperçu s'affiche avec 7 colonnes. Cliquer sur **Charger**.
4. Refaire la même chose avec `quarts_heure.csv`.
5. À droite, le panneau **Données** montre les deux tables.

## 2. Mettre les heures dans l'ordre de la nuit

Sans cette étape, 00 h serait affiché avant 18 h.

1. Dans le panneau **Données**, ouvrir `quarts_heure` et cliquer une fois sur le mot `heure` (pas sur la case).
2. En haut, onglet **Outils de colonne**, cliquer sur **Trier par colonne**, puis sur `ordre`.

## 3. Créer les mesures

Pour chaque ligne du premier bloc : clic droit sur la table `nuits`, **Nouvelle mesure**, effacer le texte, coller la ligne, puis Entrée.

```
CO2 évité (kg) = SUM(nuits[evite_g]) / 1000
CO2 évité (%) = SUM(nuits[evite_g]) / SUM(nuits[immediat_g])
CO2 perdu (kg) = SUM(nuits[perdu_g]) / 1000
Mauvaises nuits = SUM(nuits[mauvaise_nuit])
Recharge immédiate (kg) = SUM(nuits[immediat_g]) / 1000
Notre planning (kg) = SUM(nuits[planning_g]) / 1000
Meilleur possible (kg) = SUM(nuits[ideal_g]) / 1000
```

Même chose, avec un clic droit sur la table `quarts_heure` :

```
CO2 moyen (g/kWh) = AVERAGE(quarts_heure[co2_g_par_kwh])
Voitures, immédiat = AVERAGE(quarts_heure[voitures_immediat])
Voitures, planning = AVERAGE(quarts_heure[voitures_planning])
```

Ensuite, cliquer sur `CO2 évité (%)` dans le panneau **Données**. En haut, onglet **Outils de mesure**, cliquer sur le bouton **%** et mettre 1 décimale.

## 4. Ajouter les quatre chiffres du haut

1. Cliquer dans une zone vide de la page.
2. Dans le panneau **Visualisations**, cliquer sur **Carte**.
3. Cocher `CO2 évité (kg)`. Placer la carte en haut à gauche et la réduire.
4. Cliquer à côté, dans le vide, et recommencer avec `CO2 évité (%)`, `Mauvaises nuits` et `CO2 perdu (kg)`.

Si une carte arrondit trop, la sélectionner, puis **Visualisations**, l'icône de pinceau, **Valeur** (ou **Valeur de légende**) : mettre **Unités d'affichage** sur **Aucun** et 1 décimale.

## 5. Comparer les trois cas

1. Cliquer dans le vide, puis choisir **Histogramme groupé**.
2. Cocher `Recharge immédiate (kg)`, `Notre planning (kg)` et `Meilleur possible (kg)`. Elles vont dans **Axe Y**. Laisser **Axe X** vide.
3. Le placer au milieu à gauche.
4. Pinceau, **Étiquettes de données** : activer.

## 6. Montrer chaque nuit

1. Cliquer dans le vide, puis choisir **Histogramme groupé**.
2. Glisser `nuits[nuit]` dans **Axe X**. Si Power BI ajoute année, trimestre et mois, cliquer sur la petite flèche à côté de `nuit` et choisir `nuit` au lieu de **Hiérarchie de dates**.
3. Glisser `CO2 évité (kg)` dans **Axe Y**.
4. Le placer au milieu à droite. Les barres sous zéro sont les mauvaises nuits : il faut les laisser.

## 7. Montrer pourquoi ça marche

1. Cliquer dans le vide, puis choisir **Graphique en courbes et histogramme groupé**.
2. Glisser `quarts_heure[heure]` dans **Axe X**.
3. Glisser `Voitures, immédiat` et `Voitures, planning` dans **Axe Y de la colonne**.
4. Glisser `CO2 moyen (g/kWh)` dans **Axe Y de la ligne**.
5. Le placer en bas, sur toute la largeur. L'axe doit commencer à 18 h et finir à 07 h. Sinon, cliquer sur les **…** du graphique, **Trier l'axe**, choisir `heure`, puis **Tri croissant**.

## 8. Titre et enregistrement

1. Onglet **Insertion**, **Zone de texte** : « CO2 évité en rechargeant 200 voitures la nuit, du 29/11 au 28/12/2026 ».
2. Ajouter une petite zone de texte en bas : « CO2 réel : éCO2mix, RTE. Voitures simulées. Nuits passées rejouées. »
3. **Fichier**, **Enregistrer sous**, `docs/recharge.pbix`. Ne pas cliquer sur **Publier**.

## Vérifier

| Endroit | Valeur attendue |
|---|---|
| CO2 évité | 604,3 kg et 12,7 % |
| Mauvaises nuits | 9 |
| CO2 perdu ces nuits-là | 69,3 kg |
| Recharge immédiate, planning, meilleur possible | 4 773,6 kg, 4 169,3 kg et 4 018,6 kg |
| À 19 h | 40,6 g/kWh, 81 voitures en immédiat, 0 avec le planning |
| À 03 h | 31,7 g/kWh, 3,4 voitures en immédiat, 81 avec le planning |

Les 604,3 kg comptent déjà les mauvaises nuits. Il ne faut donc pas leur enlever les 69,3 kg.
