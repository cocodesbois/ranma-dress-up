# Architecture de Ranma Dress-up Studio

L'application est statique, en modules ES TypeScript, servie et construite par
Vite. Elle n'a ni serveur applicatif ni stockage persistant. Le catalogue et les
presets sont des données versionnées ; le look courant vit uniquement en mémoire.
Un projet avec une garde-robe mais sans preset démarre avec un look vide.

## Structure et responsabilités

| Module                                     | Rôle et dépendances                                                                                                                                                                                                                                    |
| ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `src/main.ts`                              | Point d'entrée chargé par `index.html` : construit les dépendances, monte Vue et enregistre le service worker. Aucun export public.                                                                                                                    |
| `src/types.ts`                             | Contrats TypeScript partagés, importés uniquement comme types. Aucune valeur métier à l'exécution.                                                                                                                                                     |
| `src/data/project-config.json`             | Contrat partagé identité, déploiement, palette sélectionnée, métadonnées PWA, catégories, règles, valeurs par défaut, composition et options d'import numéroté propres au projet ; lu par TypeScript, Vite et les outils Python.                       |
| `src/data/color-palettes.ts`               | Onze palettes et leurs jetons CSS sémantiques ; la palette choisie est configurée dans `project-config.json`.                                                                                                                                          |
| `src/data/project-theme.ts`                | Résout la palette choisie à la compilation et échoue explicitement si son identifiant est inconnu.                                                                                                                                                     |
| `src/data/app-metadata.ts`                 | Contrat typé de l'identité de l'application exposée au shell Vue.                                                                                                                                                                                      |
| `src/data/pwa-metadata.ts`                 | Contrat typé des couleurs et métadonnées PWA consommées par Vite, séparé de l'identité d'exécution.                                                                                                                                                    |
| `src/data/project.ts`                      | Adaptateur de build typé reliant le catalogue aux défauts et à la composition du contrat partagé.                                                                                                                                                      |
| `src/data/sprite-catalog.ts`               | Export par défaut du `Catalog` : fond, personnage, catégories et règles issus du contrat partagé, `Item` et `Outfit` maintenus ici.                                                                                                                    |
| `src/data/sprite-manifest.ts`              | Export par défaut du manifest généré : dimensions du document, URLs WebP et offsets de recadrage par clé PNG.                                                                                                                                          |
| `src/core/catalog-model.ts`                | Valide et résout les presets, y compris les paires de catégories incompatibles ; fournit les recherches par ID, look, preset par défaut et exclusions. Sans DOM.                                                                                       |
| `src/core/state-store.ts`                  | État Vue réactif isolé : `Look`, chargements, statut, contrôles de presets, panneau responsive, disponibilité du preview et jetons de sélection. Expose une vue en lecture seule aux interfaces Vue et conserve ses actions typées. Sans DOM ni rendu. |
| `src/render/image-loader.ts`               | Deux caches distincts (chargements en cours, images décodées), résolution PNG → WebP par le manifest, préchargement adjacent et en arrière-plan.                                                                                                       |
| `src/render/canvas-renderer.ts`            | Composition des calques selon le projet, géométrie de scène, redimensionnement selon la densité de pixels et export PNG à taille fixe. Lit le store via des getters et ne charge pas d'images.                                                         |
| `src/render/create-preview.ts`             | Fournit la factory qui construit le renderer et le contrôleur de tenue pour le canvas monté, à partir des dépendances fournies par `main.ts`.                                                                                                          |
| `src/pwa/register-offline-support.ts`      | Enregistre le service worker après le chargement de la page, publie son statut et nettoie ses écouteurs au démontage.                                                                                                                                  |
| `scripts/project-metadata.ts`              | Génère le HTML initial et le manifeste installable depuis l'identité ; le plugin Vite sert le même manifeste en développement et en production.                                                                                                        |
| `scripts/import-project.py`                | Découvre les PNG de `.tmp`, produit le même plan pour simulation/application, génère et valide le projet en staging puis publie le remplacement complet.                                                                                               |
| `scripts/project_import_transaction.py`    | Vérifie chemins et empreintes, conserve sauvegardes et journal avant écriture, publie fichier par fichier et restaure sans écraser les modifications externes détectées.                                                                               |
| `src/ui/outfit-controller.ts`              | Orchestre sélections, exclusivités, chargements, mutations du store et redessin explicite du canvas.                                                                                                                                                   |
| `src/ui/wardrobe-island.vue`               | Région Vue des catégories et cartes accessibles et avis de reprise ; délègue les actions au contrôleur.                                                                                                                                                |
| `src/ui/item-thumbnail.vue`                | Présente la miniature d'un item et dessine le sprite sur canvas si son image échoue, sans rendre le cache réactif.                                                                                                                                     |
| `src/ui/status-controller.ts`              | Publie les messages de statut dans le store.                                                                                                                                                                                                           |
| `src/ui/wardrobe-panel.vue`                | Présente les presets et le panneau responsive non modal, gère les attributs de dialogue, le focus et Échap, et contient la garde-robe Vue.                                                                                                             |
| `src/ui/status-view.vue`, `reset-view.vue` | Présentent le statut réactif et l'action Reset déléguée au contrôleur.                                                                                                                                                                                 |
| `src/ui/app-view.vue`                      | Présente le shell et le canvas stable ; délègue ses actions et le cycle de vie du preview au composable.                                                                                                                                               |
| `src/ui/use-app-preview.ts`                | Reçoit les services composés par `main.ts`, initialise le preview après montage, observe taille et densité, orchestre les actions et l'export PNG, puis nettoie les observateurs au démontage.                                                         |
| `src/styles/main.css`                      | Présentation responsive ; le seuil mobile utilisé par les contrôleurs est de 720 px.                                                                                                                                                                   |

## Flux des données

```text
project-config.json ──→ app-metadata ──→ shell Vue et HTML Vite
         └──→ pwa-metadata ──→ meta HTML, manifeste et icônes
         └──→ project-theme ──→ palette CSS statique incluse au HTML
         │
         ├──→ sprite-catalog.ts ──→ catalog-model ──→ presets validés
         └──→ outils Python d'import                     │
project.ts ─────────────────────────────────────────────────────────┴──→ défauts résolus
    │                                          │
    └──→ services Vue                           ▼
                                           state-store
                                               ▲
DOM ──→ application Vue ──→ outfit-controller ──→ state-store
                                        │                    │
                                        │                    ├──→ island Vue
                                        │                    └──→ autres régions Vue
                                        ├──→ image-loader ───────→ sprites
                                        └──→ canvas-renderer ──→ canvas
                                               ▲
                                               └── manifest
```

Le câblage se fait dans `main.ts`, sans globales applicatives `window.RanmaDressUp*`.
Vue possède le DOM persistant de l'interface ; les contrôleurs orchestrent les
actions et publient l'état via le store sans écrire directement dans les nœuds de
présentation. Les factories reçoivent leurs collaborateurs et les tests injectent
des doubles pour les API du navigateur, les images ou le contexte canvas sans
lancer de navigateur ; les tests de présentation s'exécutent dans jsdom.

L'identité du projet est injectée dans le shell Vue et le HTML livré avant
l'exécution de Vue. Les métadonnées PWA restent séparées et alimentent les
balises du navigateur, le manifeste et les icônes. La palette sélectionnée dans
`appearance.paletteId` est résolue à la compilation et ses jetons CSS sont
intégrés au HTML statique ; l'application n'offre pas de sélection de palette à
l'exécution. Vite génère le manifeste depuis les métadonnées PWA, sert ce
manifeste en développement et inclut son contenu dans le cache hors ligne de
production. Le service worker utilise l'identifiant du projet et son périmètre
d'enregistrement pour isoler les caches, puis remplace l'ancienne version de ce
même déploiement lors de l'activation.

Le shell `app-view.vue` synchronise les classes de mise en page du `body` avec
l'état du panneau dans le store et les retire à son démontage. Le panneau gère
ses interactions et son focus sans posséder le cycle de vie de ces classes.

### Périmètre du store

L'analyse de l'étape 6 retient un seul store par application, avec la réactivité
native de Vue, plutôt qu'un découpage ou Pinia. Avant nettoyage, le store exposait
22 méthodes : trois n'étaient utilisées que par les tests et ont été retirées.
Le panneau consomme le look, les presets et le layout ; la garde-robe consomme
le look, la catégorie et son chargement ; le shell et le contrôleur de statut
consomment les états de présentation. Le contrôleur de tenue coordonne ces
domaines sans dupliquer leur état, et les services PWA et de preview publient
respectivement les états hors ligne et de téléchargement.

L'invariant est un look courant et un seul jeton de sélection de preset par
instance de store, construite une fois dans `main.ts`. Le jeton de chargement de
catégorie est distinct : il protège la disponibilité des items, pas la sélection
du look. Une sélection manuelle ou Reset invalide la sélection de preset ; un
preset ou Reset publie aussi le résultat de la catégorie active et invalide ses
chargements antérieurs. Ces transitions restent explicites dans le contrôleur et
sont couvertes par les tests de chargement et d'exclusivité. Les actions du store
restent le seul moyen de modifier l'état ; les images et le canvas restent hors
réactivité. Un découpage ou Pinia ajouterait ici du câblage sans supprimer de
comportement dupliqué ni répondre à un besoin d'état partagé entre instances.

Sur grand écran (au-delà de 720 px), le preview détermine la hauteur commune des
deux panneaux : leurs bords supérieur et inférieur sont alignés, sans déformer
l'image. La garde-robe utilise `contain: size` pour que son contenu n'agrandisse
pas la rangée ; seule sa liste d'objets défile. Le panneau mobile conserve sa mise
en page indépendante.

Sur grand écran, l'en-tête et la zone de travail partagent les mêmes limites
(`--workspace-max-width` et `--workspace-gutter`) pour aligner le logo à gauche et
les actions à droite.

La présentation utilise un fond bleu uni, des surfaces planes sans bordure de
panneau ni ombre, et un rayon partagé `--radius` pour les composants. Les contours
restent réservés à la sélection des objets et au focus clavier.

Les boutons de catégories affichent une coche dans un disque à gauche du libellé
quand un objet est porté dans cette catégorie, indépendamment de la catégorie
consultée. Leur nom accessible indique aussi « item equipped » ; `aria-pressed`
reste réservé à la catégorie consultée. Les indicateurs suivent les presets, les
sélections manuelles, les exclusions, le retrait d'un objet et Reset.

La région `wardrobe-island.vue` lit la catégorie, le look et le résultat de
chargement du store réactif. Le contrôleur ne modifie pas les nœuds de cette
région ; il signale au store le début et le résultat d'un chargement, puis le
composant affiche les cartes à partir des IDs disponibles publiés avec ce résultat,
l'avis partiel ou le bouton de reprise. Les images et leurs caches restent dans
`image-loader`, hors de la réactivité Vue.

Les couleurs de l'interface, la typographie, les espacements réutilisés, les tailles
de contrôles, le focus, les durées de transition et les niveaux de superposition
sont définis comme propriétés personnalisées dans `:root` de `main.css`. Les
variantes responsive redéfinissent ces variables si nécessaire. Les seuils des
media queries et les ajustements géométriques propres à un composant restent
littéraux ; les proportions du document proviennent du manifest. Les propriétés
personnalisées ne peuvent pas remplacer les seuils dans les conditions des media
queries.

### Démarrage

1. `project.ts` rassemble le catalogue et les valeurs par défaut de ce build.
   Le modèle transforme chaque `Outfit` en preset avec ses objets `Item` résolus
   et son `Look` complet (catégorie → ID ou `null`). Il vérifie les identifiants
   et références, puis les exigences et exclusions déclarées par le projet.
2. `main.ts` vérifie que le preset préféré et la catégorie initiale du projet
   existent dans le catalogue, puis copie le look du preset dans un nouveau store.
   Sans catégorie ni preset, deux valeurs `null` produisent un look vide.
   Une référence manquante produit une erreur explicite au démarrage ; le projet
   n'hérite pas silencieusement du premier preset.
3. Après montage du canvas, le composable initialise le renderer et le contrôleur,
   branche les observateurs de taille/densité, puis appelle `startApp()`.
4. Le contrôleur charge le fond, le personnage et les pièces sélectionnées, qui sont
   requis, puis le reste de la catégorie initiale configurée, facultatif. Il publie le
   résultat du chargement au store, marque le preview prêt, puis dessine et
   précharge les presets voisins et les autres pièces. Vue affiche les options et
   les cartes depuis l'état réactif.

### Sélections et concurrence

- Une sélection de catégorie publie son état de chargement, puis charge ses images
  avant d'afficher les cartes. Un échec ne vide pas la grille : les cartes dont le
  sprite est décodé sont affichées, un avis avec un bouton « Try again » remplace
  les autres et le statut indique combien d'images ont échoué. Un jeton empêche une
  réponse devenue obsolète de remplacer l'état de la catégorie active ou de signaler
  une erreur.
- Une sélection manuelle applique les exclusions déclarées dans le catalogue
  (`incompatibleCategories`) et vérifie que les exigences restent satisfaites
  avant de modifier le store, synchroniser le preset reconnu et redessiner.
- Une sélection de preset obtient un jeton monotone du store. Après chargement,
  seul le jeton encore courant peut appliquer le look ou signaler une erreur.
  Les sélections manuelles et Reset invalident les requêtes en cours et libèrent
  immédiatement les contrôles ; Vue affiche le preset demandé ou celui qui
  correspond au look courant.
- Deux caches distincts conservent les chargements en cours et les images décodées.
  `loadImage()` renvoie toujours une promesse. `getSprite()` ne renvoie un sprite
  que lorsque l'image est décodée. `getMissingSourcesForPreset()` compte aussi comme
  manquantes les images encore en cours de chargement : une sélection de preset
  attend alors leur fin au lieu de dessiner trop tôt. Un échec est retiré du cache
  pour permettre une nouvelle tentative.
- Au démarrage, le fond, le personnage et le look courant sont requis : leur échec
  est signalé et l'application ne démarre pas. Les autres pièces de la catégorie
  initiale sont facultatives et l'avis de reprise de la garde-robe s'applique.
- Les erreurs de sélection/démarrage sont transmises au statut et à la console ;
  les erreurs de préchargement sont journalisées sans bloquer la sélection.

## Contrats et invariants

Les types `Catalog`, `Item`, `Outfit` et `Look` sont définis dans `src/types.ts`,
avec les contrats auxiliaires `Placement`, `Crop`, `Layer`, `Category`,
`CompositionLayer`, `SceneShadow`, `OutfitPreset`, `SpriteManifest` et `Sprite`.
Les catégories sont des données de projet ; le modèle vérifie à l'exécution leurs identifiants et références. Le
tableau `catalog.categories` détermine l'ordre d'affichage, indépendamment de
la composition définie dans `project-config.json`. Celle-ci place le personnage de base et
chaque catégorie exactement une fois ; elle peut placer des catégories derrière
le personnage.

- `Outfit` est une définition de preset : ses clés omises sont des catégories vides.
- `Look` est la sélection courante : les catégories vides sont représentées par
  `null`. Les IDs de catégories restent des chaînes afin que le catalogue soit la
  source de vérité ; le modèle et les tests vérifient les références à l'exécution.
- `project-config.json` est la source commune des catégories, des règles de
  garde-robe et des valeurs par défaut. `sprite-catalog.ts` l'utilise directement ;
  les outils Python lisent le même JSON plutôt que d'analyser le format TypeScript
  pour découvrir les catégories ou les règles.
- `ProjectData` regroupe le catalogue, les valeurs de build `preferredPresetId`
  et `initialCategory`, ainsi que la composition de la scène. Le preset préféré
  et la catégorie initiale doivent exister dans ce catalogue, sauf pour un projet
  sans catégories ni presets où ces deux valeurs sont `null`. La catégorie
  initiale est aussi celle que Reset restaure. La composition place le personnage
  de base et chaque catégorie une seule fois ; son ordre est sous la responsabilité
  du propriétaire du projet et l'ombre du sol est facultative.
- Le store copie le look initial et les looks de remplacement. `getOutfit()` expose
  une vue réactive en lecture seule du look courant ; seules les actions du store
  peuvent le modifier. Après un remplacement, il faut rappeler `getOutfit()` pour
  obtenir la nouvelle vue. Les valeurs du look sont des chaînes ou `null`.
- Les boutons None ne sont proposés que si leur activation conserve toutes les
  catégories et groupes requis. Le contrôleur vérifie aussi les sélections
  manuelles avant de retirer des catégories incompatibles.
- `Catalog.requiredCategories` liste les catégories toujours requises ;
  `requiredCategoryGroups` liste les groupes dont au moins une catégorie doit
  être sélectionnée. Les deux peuvent être vides. Le modèle valide ces règles
  et refuse les configurations contradictoires ou impossibles.
- `Catalog.incompatibleCategories` liste des paires de catégories qui ne se portent
  pas ensemble. Une paire vaut dans les deux sens, le modèle refuse un preset qui
  combine les deux catégories et le contrôleur applique les exclusions à la
  sélection manuelle sans retirer silencieusement une catégorie requise. Ces
  règles et l'ordre de dessin Ranma sont détaillés dans
  [les contraintes techniques](../.github/technical-constraints.md).
  Les robes et les combinaisons (`jumpsuits`) restent au-dessus des chaussures.
  Les tabliers et robes-tablier (`aprons`) sont des calques facultatifs au-dessus
  des vêtements et sous les cheveux ; ils ne suffisent pas seuls à valider un
  preset avec les cheveux. Les combinaisons excluent pantalons, robes et
  bodysuits, mais restent compatibles avec les tops et les sous-vêtements.
  les robes et les tops s'excluent mutuellement. Ces exemples décrivent les
  règles de Ranma ; chaque projet déclare ses propres exigences et exclusions. Les
  gants et les bracelets ne peuvent pas être portés ensemble.

## Assets et géométrie

Les exports Photoshop de même taille restent intacts dans `assets/sprites/`.
Leur chemin `assets/sprites/<nom>.png` est une clé stable du catalogue et du
manifest, pas l'URL chargée par le navigateur.

`scripts/optimize-sprites.py` produit les WebP sous `public/images/optimized/`
et le manifest sous `src/data/`. Le script écrit aussi l'en-tête JSDoc du manifest :
ne pas modifier ce fichier généré manuellement. Les miniatures sont produites dans
`public/images/thumbnails/` par les scripts de préparation ou de génération.
Vite copie `public/` dans `dist/` et utilise la base relative `./` ; les URLs du
manifest commencent donc par `images/`, sans préfixe `public/`.

`scripts/prepare-sprites.py` importe les exports explicites
`<category-id>__<item-id>.png` et les alias historiques déclarés par le projet
dans `project-config.json`. Les noms explicites gardent l'ID exact ; les alias
sont comparés sans tenir compte de la casse et normalisent leur suffixe
numérique. Avec `--update-catalog` ou `--outfit`, les items numérotés ne forment
un preset que si une catégorie déclencheuse configurée est présente. Les valeurs
par défaut du projet complètent les catégories manquantes si leurs items existent
dans ces catégories ; les sélections explicites peuvent compléter ou remplacer
ces valeurs, mais pas contredire un nouvel item importé. Les groupes incomplets
ou incompatibles échouent aux mêmes vérifications de règles que le catalogue
TypeScript. Un groupe sans déclencheur est ignoré ; une spécification explicite
correspondante reste un preset autonome. Sans mise à jour du catalogue, aucun
preset n'est créé.

Les IDs de preset contiennent uniquement des chiffres ASCII ; le modèle runtime
et l'importeur rejettent les IDs non numériques. Les IDs sont comparés après
normalisation des zéros initiaux, sans réécrire les IDs existants. Chaque item
sélectionné dans un preset doit aussi se terminer par des chiffres ASCII. La
mise à jour conserve les records, commentaires et champs personnalisés du
catalogue, et s'arrête si un record ne peut pas être interprété sans risque.
`--dry-run`
vérifie les noms, collisions insensibles à la casse, artwork, dimensions,
groupes et règles sans écrire. L'application copie les PNG vers `assets/sprites/`
en laissant les exports source intacts, prépare le catalogue, les miniatures,
WebP et manifest en staging, puis publie les changements avec rollback ; si le
rollback échoue, un dossier de récupération contient les sauvegardes et les
consignes exactes.
`scripts/generate-thumbnails.py --dry-run` vérifie également ses sources et
recadrages avant de générer les images.

Le canvas représente tout le document Photoshop. Les placements, recadrages des
miniatures et offsets du manifest sont en pixels du document ; l'échelle du WebP
ne change pas l'alignement. Le fond n'est jamais recadré. Le renderer compose le
fond, l'ombre facultative, le personnage et les vêtements selon l'ordre défini
par le projet. Il vérifie que le personnage et chaque catégorie figurent une
seule fois. Le ratio transmis par le manifest alimente aussi le layout CSS, puis
le renderer adapte la résolution du canvas à ses dimensions CSS et à
`devicePixelRatio`.

Le téléchargement n'enregistre pas le canvas visible, dont la taille dépend de la
fenêtre et de la densité d'écran. `exportPreview()` redessine le look, avec la même
composition, sur un canvas hors écran de largeur fixe (2400 px, plafonnée à la
résolution des WebP) : le PNG obtenu est identique quel que soit l'appareil.

## Typage et vérifications

`vue-tsc` vérifie les modules TypeScript de l'application et les templates `.vue`
en mode strict sans émettre de fichiers ; `tsconfig.node.json` vérifie le validateur
du catalogue avec les types Node. `tsconfig.test.json` vérifie les tests et leurs
doubles en mode strict. Vite et son plugin Vue produisent le JavaScript du site.
ESLint et Prettier couvrent aussi les composants `.vue`. Les configurations
d'outillage restent en JavaScript.

```powershell
npm run typecheck
npm run lint
npm run format:check
npm test
```

Ne pas masquer les erreurs par `@ts-ignore`, `any` ou un cast non justifié.
Les types n'excluent pas la validation des données à l'exécution. ESLint utilise
le parseur Babel pour la syntaxe TypeScript ; les noms non définis et les variables
locales inutilisées des fichiers TypeScript sont vérifiés par le compilateur.

La CI applique lint, format, types, validation du catalogue, tests, vérification des
sprites et build Vite. Les PR vers `main` ou `develop` construisent `dist/` sans
déploiement ; seuls les pushs sur `main` et les lancements manuels sur `main`
peuvent déclencher le déploiement Pages. Les vérifications navigateur
(parité visuelle, panneau mobile, téléchargement PNG, preview et Pages) restent à
la charge du mainteneur conformément au [plan de migration](migration-vite.md).
