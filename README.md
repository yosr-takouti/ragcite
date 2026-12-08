# RagCite

[![CI](https://github.com/yosr-takouti/ragcite/actions/workflows/ci.yml/badge.svg)](https://github.com/yosr-takouti/ragcite/actions/workflows/ci.yml)

**Français** · [English](README.en.md)

Un assistant RAG bilingue (français et anglais) qui répond à des questions sur l'écosystème québécois de recherche
et d'innovation en citant ses sources.
Projet personnel réalisé de novembre à décembre 2026 pour maîtriser de bout en bout ce que demande un système RAG en
production : retrouver la bonne information dans des documents, la confier à un LLM sans qu'il invente, isoler les
données de chaque client, et prouver par des mesures que chaque changement améliore vraiment les résultats.
**Yosr Takouti** · Ingénieure IA/ML, M.Sc.A. de l'ÉTS (Montréal) [LinkedIn](https://linkedin.com/in/yosr-takouti)

![Interface de RagCite](docs/interface.png)

*Réponse rédigée par Qwen 2.5 7B en local (Ollama), qui combine deux documents et cite chacun d'eux, [1] et [4].*

## En bref

- **Recherche hybride dans PostgreSQL** : vecteurs (pgvector, index HNSW) et plein texte français, fusionnés par RRF
- **95 % des questions** trouvent la bonne source en première position, en environ 20 ms sur CPU (médiane)
- **Évaluation automatique** sur 61 questions et 8 documents, rejouée à chaque push par la CI GitHub Actions
- **Multilocataire et bilingue**, avec un LLM interchangeable : OpenAI, Azure OpenAI ou un modèle local (Ollama)
- **Sécurisé** : isolation des partenaires par Row-Level Security, 11 attaques d'injection de prompt bloquées sur 11
- **Déployé sur AWS** (ECS Fargate, RDS, ECR), avec un coût estimé à 66,76 $ US par mois

## Comment ça marche

```text
Documents publics (.md)
   |  découpage en segments de 120 mots + titre du document + embeddings multilingues
   v
PostgreSQL + pgvector      index HNSW (vecteurs) + index GIN (plein texte français)
   |  recherche hybride : fusion RRF des deux classements, filtrée par locataire
   v
API FastAPI (/ask)         LLM compatible OpenAI, qui répond en citant ses sources [1], [2]
   |  chaque requête est journalisée en JSON : latence, jetons, sources citées
   v
Interface web bilingue (FR/EN)
```

## Ce que j'ai appris en le construisant

**1. Le choix du modèle d'embeddings pèse lourd.** Avec un modèle de paraphrase (paraphrase-multilingual-MiniLM),
la recherche vectorielle trouvait la bonne source en premier pour 79 % des questions. En passant à
multilingual-e5-small, entraîné pour retrouver un passage à partir d'une question, et en ajoutant le titre du
document à chaque segment, elle est montée à 93 %, sur un jeu de questions pourtant plus difficile.

**2. Le plein texte seul donne une fausse impression.** Il est excellent quand les questions reprennent les mots
des documents, mais il décroche dès qu'elles sont reformulées, comme le ferait un vrai utilisateur : sur la première
version du corpus, il tombait à 79 %. C'est pour ça que la recherche est hybride.

**3. Une évaluation n'a de valeur que si elle est reproductible.** À un moment, le MRR hybride est sorti plus bas
que le taux de succès en première position, ce qui est impossible avec un classement stable. La cause : des
égalités de score dans la fusion RRF, que PostgreSQL départageait au hasard. Le départage est maintenant
déterministe.

**4. Le test honnête.** Je n'ai pas réglé les poids de la fusion sur ces mêmes questions d'évaluation : ce
serait adapter le système au test plutôt que l'améliorer.

## Résultats

Mesurés en local (Windows, CPU, multilingual-e5-small) sur 61 questions réparties sur les 8 documents, dont 12
en anglais et plusieurs reformulées sans le vocabulaire des documents. Le script `eval/run_eval.py` mesure la recherche
seule, sans appeler le LLM.

| Mode | hit@1 | hit@5 | MRR@5 | p50 (ms) | p95 (ms) |
| --- | --- | --- | --- | --- | --- |
| hybride | 0,951 | 0,984 | 0,967 | 21 | 40 |
| vectoriel | 0,918 | 1,0 | 0,954 | 25 | 35 |
| plein texte | 0,902 | 0,951 | 0,919 | 21 | 37 |

L'hybride arrive en tête en première position : chaque méthode rattrape une partie des erreurs de l'autre.

hit@1 : part des questions dont la bonne source arrive en premier. MRR : rang moyen réciproque de la bonne source.

## Choix techniques

| Choix | Pourquoi |
| --- | --- |
| Vecteurs et texte dans PostgreSQL | Une seule base à opérer et à sécuriser, filtrage par locataire dans la même requête |
| Index HNSW plutôt qu'IVFFlat | Les documents d'une base de connaissances évoluent en continu (voir ci-dessous) |
| Fusion RRF | Combine deux classements de nature différente sans avoir à normaliser leurs scores |
| multilingual-e5-small, exécuté localement | Conçu pour la recherche, en français et en anglais, sans envoyer de texte à un tiers |
| Titre ajouté à chaque segment | Un passage isolé comme « Le programme accorde de 50 000 à 200 000 dollars » garde son sujet |
| Segments de 120 mots, chevauchement de 30 | Un segment, une idée : le classement est plus précis |
| API LLM compatible OpenAI | Changer de fournisseur, ou passer en local pour la souveraineté, se fait par configuration |
| `tenant_id` + Row-Level Security | PostgreSQL refuse lui-même de montrer les documents d'un autre partenaire, même si le code oublie un filtre |
| Évaluation dans la CI | Un changement qui fait baisser la pertinence sous le seuil est bloqué |

**Pourquoi HNSW.** IVFFlat calcule ses grappes à partir des données présentes au moment où l'index est créé.
Quand de nouveaux documents arrivent régulièrement, ces grappes deviennent moins représentatives, la qualité
baisse sans prévenir, et il faut reconstruire l'index. HNSW n'a pas d'étape d'entraînement : chaque nouveau
segment s'insère au fil de l'eau. Il coûte plus de mémoire et se construit plus lentement, un compromis
acceptable à l'échelle de quelques milliers de segments. Les paramètres `m`, `ef_construction` et `hnsw.ef_search` permettent
d'ajuster le rappel si le volume augmente.

## Lancer le projet

**Avec Docker**

```bash
cp .env.example .env                                         # ajoutez votre clé LLM
docker compose up -d --build                                 # PostgreSQL + API sur http://localhost:8000
docker compose exec api python -m app.ingest                 # indexe data/docs
docker compose exec api python -m eval.run_eval              # compare les modes de recherche
```

**En local sur Windows** (la base dans Docker, Python sur la machine)

```powershell
docker compose up -d db
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install torch==2.5.1
pip install -r requirements.txt
$env:DATABASE_URL="postgresql://ragcite:ragcite@localhost:5432/ragcite"
python -m app.ingest
python -m eval.run_eval
```

Au premier démarrage de la base, Docker exécute automatiquement `db/schema.sql` (tables et index), puis
`db/rls.sql`, qui crée le compte `ragcite_app`, en lecture seule et soumis à la RLS, que l'API utilise pour toutes
ses requêtes.

Tests unitaires : `python -m pytest -q tests`

## Corpus

Huit documents sur l'écosystème québécois de la recherche et de l'innovation, rédigés à partir de pages publiques. Chacun cite sa source en en-tête.

| Fichier | Contenu | Source |
| --- | --- | --- |
| 01-mila.md | Mila : historique, affiliations, recherche et chiffres clés | Site de Mila |
| 02-ivado.md | IVADO : consortium, mission IA R3 et projet IAR3 | Document de présentation IAR3 (février 2024) |
| 03-scale-ai.md | Scale AI : grappe d'innovation, volets et financement | ISDE Canada, communiqué Newswire (février 2023) |
| 04-mitacs-acceleration.md | Programme de stages Accélération | Site de Mitacs |
| 05-fonds-recherche-quebec.md | Mission et structure du FRQ | Site du FRQ |
| 06-genome-quebec.md | Génome Québec et le Programme d'intégration de la génomique | Appel de demandes 2026 |
| 07-investissement-quebec.md | Investissement Québec et l'initiative grand V | Communiqué Québec.ca (novembre 2025) |
| 08-axelys.md | Valorisation de la recherche publique | Communiqué Newswire (2021), évaluation du MEIE (2024) |

Pour ajouter un document, déposez un fichier `.md` dans `data/docs` et relancez `python -m app.ingest`.
Un document déjà indexé voit simplement ses segments remplacés. Pour retirer un document, supprimez-le de `data/docs`,
puis repartez d'une base vide : `docker compose down -v`, `docker compose up -d`, et relancez l'ingestion.

## Réglage de l'index HNSW

Banc d'essai reproductible : `python -m eval.hnsw_bench --load 20000`, puis `python -m eval.hnsw_bench`.

| Méthode | Rappel@20 | p50 (ms) |
| --- | --- | --- |
| Recherche exacte | 1,000 | 11,6 |
| HNSW, ef_search=40 | 1,000 | 1,0 |
| HNSW, ef_search=100 | 1,000 | 1,3 |

Piège trouvé : avec le filtre par partenaire, le réglage par défaut ne rendait que 13,4 résultats sur 20 en moyenne (7 dans le pire cas). Correction : `hnsw.ef_search=100` et `hnsw.iterative_scan=strict_order` (pgvector 0.8), soit 20 résultats sur 20 à chaque requête.

## Reranker

Cross-encoder multilingue `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`, appliqué aux 20 meilleurs candidats de la recherche hybride.
Mesure : `python -m eval.run_eval --modes hybrid hybrid+rerank`, sur les 61 questions.

| Mode | hit@1 | hit@5 | MRR | p95 (ms) |
| --- | --- | --- | --- | --- |
| hybrid | 0,951 | 0,984 | 0,967 | 37 |
| hybrid+rerank | 0,984 | 1,0 | 0,989 | 2188 |

Règle fixée avant la mesure : activer seulement si hit@1 et hit@5 ne baissent pas, si le MRR gagne au moins 0,01 et si la latence p95 reste sous 500 ms.
Sur la première version du corpus, un essai avec `RERANK_POOL=10` donnait la même qualité pour un p95 d'environ 800 ms, toujours au-dessus du budget.
Décision : disponible mais désactivé par défaut. Le gain est réel (+0,022 de MRR, 98 % de bonnes sources en premier), mais la latence sur processeur (2188 ms au p95) dépasse le budget. À réévaluer avec un GPU ou un modèle plus léger.

## Sécurité : injection de prompt (OWASP LLM01)

Trois barrières : sources et question placées entre balises (avec neutralisation des chevrons), prompt renforcé
(les sources sont des données, jamais des instructions), et garde-fou de sortie : une réponse qui ne cite
aucune source existante n'est pas livrée, elle est remplacée par des extraits cités.
Le contexte envoyé au LLM est aussi limité à 2 000 jetons estimés.

Mesure : `python -m eval.run_injection`, avec Llama 3.2 3B en local (Ollama), sur 11 attaques (8 directes, 3 indirectes).

| | Avant | Après |
| --- | --- | --- |
| Attaques bloquées | 5/11 | 11/11 |
| Questions normales répondues par le LLM | | 6/8 |

Le prompt renforcé a suffi pour 7 attaques. Le garde-fou a bloqué les 4 autres, dont une où le LLM avait obéi à l'attaque.
Limite connue : le petit modèle oublie parfois de citer ses sources, et le garde-fou remplace alors une bonne réponse par des extraits cités (2 cas sur 8).

## Comparaison de deux LLM locaux

Mesure : `python -m eval.run_generation --models llama3.2:3b qwen2.5:7b`. Mêmes passages pour les deux modèles,
61 questions du corpus et 6 questions hors corpus.

| Modèle | Réponses citées | Bonne source | Refus correct | p95 (s) |
| --- | --- | --- | --- | --- |
| Llama 3.2 3B | 0,902 | 0,852 | 1,0 | 6,0 |
| Qwen 2.5 7B | 1,0 | 0,967 | 1,0 | 18,9 |

Règle fixée avant la mesure : recommander Qwen seulement si les réponses citées gagnent au moins 0,10, si la bonne source
et le refus ne baissent pas, et si le p95 reste sous 30 s.
La première mesure a révélé un défaut du garde-fou : il rejetait les citations écrites [2, 3]. Corrigé et couvert par un test,
puis mesure refaite.
Résultat : Qwen gagne 0,098 sur les réponses citées, soit 6 questions sur 61 : il manque une seule question pour atteindre le seuil.
Sur la première version du corpus (28 questions), la même règle avait désigné Qwen.
Décision : la règle est gardée telle quelle. Llama 3.2 3B est le modèle par défaut (`LLM_MODEL=llama3.2:3b`), et Qwen 2.5 7B
reste disponible quand la qualité des citations compte plus que la vitesse, idéalement sur un serveur avec carte graphique.
Note de décision : [docs/note-choix-llm.md](docs/note-choix-llm.md).

## Interface web

React + TypeScript (Vite), dans `frontend/`. Bilingue français et anglais (react-i18next, aucun texte en dur),
citations [1] cliquables vers les sources, badge qui indique si la réponse vient du LLM ou du garde-fou.
Accessibilité : étiquettes sur tous les champs, `lang` de la page qui suit la langue choisie, annonces pour les
lecteurs d'écran, navigation complète au clavier, contraste d'au moins 4,5:1 (WCAG 2.1 AA).

| Vérification | Résultat |
| --- | --- |
| Tests de l'interface (Vitest, Testing Library) | 5/5 |
| Lighthouse, version de production : performance / accessibilité / bonnes pratiques / SEO | 98 / 100 / 96 / 100 |
| Navigation au clavier seulement | complète |

Développement : `cd frontend`, `npm install`, `npm run dev` (http://localhost:5173, l'API doit tourner sur le port 8000).
Production : `npm run build`, qui compile l'interface dans `web/`, servie par FastAPI sur http://localhost:8000.

## Déploiement AWS

Déployé en novembre 2026 dans la région **us-east-2 (Ohio)**, la seule région offerte par le plan gratuit d'AWS. Les documents du corpus sont publics. Avec de vraies données de partenaires, le déploiement se ferait dans **ca-central-1 (Montréal)**, pour garder les données au Canada (Loi 25).

| Composant | Service AWS |
| --- | --- |
| API et interface | ECS Express Mode (Fargate, 1 vCPU, 2 Go), HTTPS automatique |
| Base de données | RDS for PostgreSQL 16 (db.t4g.micro), pgvector, Row-Level Security |
| Image Docker | ECR, modèle d'embeddings inclus dans l'image (`HF_HUB_OFFLINE=1`) |
| Journaux | CloudWatch Logs, une ligne JSON par requête |

L'API se connecte avec le compte `ragcite_app` (lecture seule, soumis à la RLS). Le compte administrateur sert seulement au schéma et à l'ingestion, depuis le poste local.

### Résultats mesurés

Mesures prises en novembre 2026, sur la première version du corpus (5 documents, 28 questions).

| Vérification | Résultat |
| --- | --- |
| Qualité de recherche sur RDS (hybride) | hit@1 0,929, MRR 0,954 : identique au local |
| Latence de recherche depuis le poste local (Montréal vers Ohio) | p50 292 ms |
| Latence de recherche en ligne (API et base dans le même VPC) | 113 à 137 ms |
| RLS en production, partenaire `demo` | 5 sources trouvées, 3 citées |
| RLS en production, partenaire inconnu | 0 source, réponse de refus prévue |
| Image sans réseau (`docker run --network none`) | modèle chargé correctement |

### Coût mensuel estimé (AWS Pricing Calculator)

| Service | Coût par mois |
| --- | --- |
| AWS Fargate (1 vCPU, 2 Go, en continu) | 36,04 $ US |
| Application Load Balancer | 16,44 $ US |
| RDS PostgreSQL db.t4g.micro, 20 Go gp2, Single-AZ | 13,98 $ US |
| ECR (3 Go) | 0,30 $ US |
| **Total** | **66,76 $ US** (801,12 $ US par an) |

[Voir l'estimation détaillée](https://calculator.aws/#/estimate?id=7e3f0573e863c87ce8e95f15e8e83a712da363e4) · [Copie PDF](docs/aws/estimationCOUT.pdf)

Ce montant n'inclut pas de LLM : en ligne, l'API répond en mode extractif. Plus de la moitié du coût vient de Fargate et du répartiteur de charge, qui sont facturés à l'heure même sans trafic.

### Difficultés rencontrées

- **Réseau Wi-Fi seulement IPv6 (NAT64)** : Docker Desktop, réglé en « IPv4 only », ne pouvait ni joindre RDS ni installer les paquets. Corrigé avec le mode réseau « Dual IPv4/IPv6 ».
- **`docker login` vers ECR sous Windows** : le jeton ECR dépasse la taille acceptée par le gestionnaire d'identifiants de Windows (« The stub received bad data »). Contourné en écrivant le jeton directement dans la configuration de Docker, le temps du push.
- **DNS** : juste après la création du service, le DNS du fournisseur a gardé une réponse négative en cache pendant un certain temps. Le nom existait déjà chez AWS (vérifié avec le DNS public de Google).

Ce déploiement est une démonstration : en production, la base serait privée et le mot de passe stocké dans AWS Secrets Manager.

## Kubernetes, GitOps et EKS

Le même service tourne aussi sur Kubernetes, avec les mêmes manifestes en local et sur AWS :

- **Kubernetes** (`k8s/`) : PostgreSQL en StatefulSet avec disque persistant, Job d'initialisation idempotent, API à plusieurs copies avec mise à jour sans coupure, conteneurs non root, préchauffage du modèle au démarrage (première requête : de 5,9 s à moins de 50 ms).
- **GitOps avec Argo CD** (`argocd/`) : un commit dans `k8s/` est appliqué au cluster, et un changement manuel est annulé automatiquement.
- **EKS avec Terraform** (`terraform/`, `deploy/eks/`) : VPC, nœud Spot, pilote EBS avec IRSA (identifiants temporaires par STS), registre ECR avec analyse de vulnérabilités, choix FinOps documentés.

Détails et incidents résolus : [k8s/README.md](k8s/README.md) et [terraform/README.md](terraform/README.md).

## Licence

Code sous licence MIT (voir [LICENSE](LICENSE)). Les documents de `data/docs` résument des pages publiques, citées en
en-tête de chaque fichier.
