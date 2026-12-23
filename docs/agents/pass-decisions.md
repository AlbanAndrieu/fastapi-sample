# Décisions différées des passes

Personne ne répond pendant une passe. Règle : un choix **réversible** se tranche
par le défaut ci-dessous et se note dans la PR ; un choix **réservé** s'ajoute ici
et la passe prend la tâche suivante. Aucune ligne n'arrête une passe.

Réservé, par nature et non par habitude : fusionner, exposer sur le WAN, activer un
profil d'isolation, manipuler un secret ou une identité, supprimer des données,
engager une dépense hors plafond.

## Le propriétaire est-il nécessaire ?

| ID | Question | Analyse critique | Défaut appliqué | Propriétaire |
| --- | --- | --- | --- | --- |
| D01 | Activer `TRUENAS_SERVICE_STATUS_RELAY_SEND_INACTIVE` (H05) ? | Drapeau réversible. La vraie condition est technique : récepteur Cloud compatible d'abord. | Reste `false` tant que la version Cloud n'est pas prouvée ; ensuite, PR Draft côté Compose. | Fusion seulement |
| D02 | Reçu `/api/homelab/versions` sur Cloud (H17) ? | C'est une mesure, pas une décision. Elle demande une identité OWNER ou une clé de diagnostic, que la passe n'a pas. | `NOT_RUN` ; aucune clé donnée à la passe. | Oui, une fois : exécuter la mesure ou désigner un exécutant autorisé |
| D03 | Accepter H17 avant de retirer les lecteurs V1 ? | L'inventaire FastAPI du 17/12 ne trouve aucun lecteur V1 : ne rien retirer ne bloque aucun code. | V1 conservée. | Oui, à la réception |
| D04 | Rendre obligatoires les jobs PostgreSQL/Redis ? | Réglage du ruleset. Attention : ces jobs sont sautés en Draft. | Pas de changement ; la PR cite leur résultat. | Oui, réglage GitHub |
| D05 | Rejeter les alertes Dependabot sans correctif ? | Inutile pour livrer, et un rejet masquerait un correctif futur. | Laisser ouvertes. | Non |
| D06 | Appels cloud des évaluations AISEC ? | Seuls la dépense et l'envoi de données comptent ; les cas sont synthétiques. | Préparer la matrice hors ligne ; aucun appel payant. | Seulement pour un budget |
| D07 | Activer FreshRSS sur le Site Alban ? | Réversible, mais sans preuve `state=published` récente la question est prématurée. | Désactivé. | Pas avant la preuve |
| D08 | Activer Deception, profils TrueNAS ou DAST connectée (H04/H10/H13) ? | Frontière de sécurité réelle : isolation non prouvée. | Code et tests hors ligne seulement. | Oui |
| D09 | Fusionner les PR Draft ? | Seule intervention récurrente : la fusion déclenche release et déploiement. | Draft verte laissée en attente, tâche suivante sur une autre branche. | Oui, par lot |

Ajouter une ligne : question, analyse critique, défaut réversible, puis pourquoi le
propriétaire serait indispensable. Sans réponse à ce dernier point, ce n'est pas une
décision du propriétaire.
