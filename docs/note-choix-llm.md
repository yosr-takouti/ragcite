# Note : choix du modèle de langue pour RagCite

**Recommandation :** utiliser Llama 3.2 3B comme modèle par défaut, et garder Qwen 2.5 7B en option quand la
qualité des citations compte plus que la vitesse.

## En une phrase
Qwen cite mieux nos documents, mais il est environ trois fois plus lent, et son gain est resté juste sous le
seuil que nous avions fixé avant la mesure : la règle désigne donc Llama par défaut.

## Ce que nous avons comparé
Deux modèles qui fonctionnent entièrement sur nos propres machines : aucune question ni aucun document
n'est envoyé à un fournisseur externe. Les deux modèles ont reçu exactement les mêmes documents,
pour 61 questions sur notre corpus et 6 questions dont la réponse n'existe pas dans nos documents.

## Résultats
| | Llama 3.2 3B | Qwen 2.5 7B |
| --- | --- | --- |
| Réponses appuyées sur nos documents | 55 sur 61 | 61 sur 61 |
| Réponses qui citent le bon document | 52 sur 61 | 59 sur 61 |
| Refuse d'inventer quand l'information n'existe pas | 6 sur 6 | 6 sur 6 |
| Temps de réponse (9 fois sur 10, moins de) | 6 secondes | 19 secondes |

## La règle fixée avant la mesure
Recommander Qwen seulement si la part des réponses appuyées sur nos documents gagne au moins 0,10, si la
bonne source et le refus ne baissent pas, et si le temps de réponse reste sous 30 secondes.
Le gain mesuré est de 0,098 (6 réponses sur 61) : il manque une seule question. Nous gardons la règle telle
qu'elle a été fixée plutôt que de l'ajuster après coup.

Sur la première version du corpus (28 questions), la même règle avait désigné Qwen. Avec un jeu de questions
plus large, l'écart entre les deux modèles s'est réduit.

## Risques et coûts
- Qwen demande environ 6 Go de mémoire et, pour répondre en quelques secondes, un serveur avec carte graphique.
- Les deux modèles sont gratuits et hébergés chez nous, ce qui simplifie la conformité à la Loi 25.
- Un garde-fou bloque toute réponse qui ne s'appuie pas sur nos documents, quel que soit le modèle : avec Llama,
  les 6 réponses sans citation valable sont remplacées par des extraits cités.
- La première comparaison a permis de trouver et de corriger un défaut du garde-fou, qui rejetait des réponses valables.

## Prochaine étape proposée
Mesurer Qwen sur un serveur avec carte graphique situé au Canada : s'il répond en quelques secondes, refaire
la comparaison avec la même règle.
