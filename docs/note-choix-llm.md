# Note : choix du modèle de langue pour RagCite

**Recommandation :** utiliser Qwen 2.5 7B comme modèle par défaut, sur un serveur adapté en production.

## En une phrase
Qwen appuie toutes ses réponses sur nos documents et trouve plus souvent le bon document, mais il est
environ trois fois plus lent sur un ordinateur portable ; en production, il devra tourner sur un serveur
équipé d'une carte graphique.

## Ce que nous avons comparé
Deux modèles qui fonctionnent entièrement sur nos propres machines : aucune question ni aucun document
n'est envoyé à un fournisseur externe. Les deux modèles ont reçu exactement les mêmes documents,
pour 28 questions sur la première version de notre corpus et 6 questions dont la réponse n'existe pas dans nos documents.

## Résultats
| | Llama 3.2 3B | Qwen 2.5 7B |
| --- | --- | --- |
| Réponses appuyées sur nos documents | 23 sur 28 | 28 sur 28 |
| Réponses qui citent le bon document | 22 sur 28 | 26 sur 28 |
| Refuse d'inventer quand l'information n'existe pas | 6 sur 6 | 6 sur 6 |
| Temps de réponse (9 fois sur 10, moins de) | 7 secondes | 25 secondes |

## Risques et coûts
- Qwen demande environ 6 Go de mémoire et, pour répondre en quelques secondes, un serveur avec carte graphique.
- Les deux modèles sont gratuits et hébergés chez nous, ce qui simplifie la conformité à la Loi 25.
- Un garde-fou bloque toute réponse qui ne s'appuie pas sur nos documents, quel que soit le modèle.
- La comparaison a permis de trouver et de corriger un défaut du garde-fou, qui rejetait des réponses valables.

## Prochaine étape proposée
Mesurer le temps de réponse de Qwen sur un serveur infonuagique situé au Canada avant de décider du déploiement.
Garder Llama 3.2 3B pour les démonstrations rapides sur ordinateur portable.