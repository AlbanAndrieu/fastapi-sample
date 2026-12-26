# Audit statique des sondes — catalogue V2 (26/12/2026)

Source : [nabla-compose #793, commit ed1d5c5](https://github.com/AlbanAndrieu/nabla-compose/tree/ed1d5c5c316af0c291a499ba32ca15ce47511729/catalog/generated), blob entities.json 5b1d76201c340fd36d590c5d5b57c145b378dbf8.

Révision : `sha256:99b429cbbe923290a51c342a063ef0e7adc2fb2838b42bf2387139d9b59a5bbf`. **Aucun résultat live ni accès LAN/OWNER.**

102 routes : 33 publiques et 69 privées ; 100 cibles TCP LAN déclarées, 2 sites externes, 11 API identifiables via contrat, 5 chemins API LAN explicites.

Lecture : « non déclaré » ne signifie pas que le service ne possède pas une API ; aucune requête vers un chemin deviné. Le vert exige une preuve, pas un port ouvert. TLS/HTTP public est échantillonné uniquement pour les routes publiques ; le LAN privé peut nécessiter un endpoint HTTP/TLS séparé. Les cibles Gatus, séries Prometheus, DNS, policy et WebSocket doivent avoir une preuve correspondante dans le snapshot ; absence de preuve = non échantillonné. Les sondes LAN sont conditionnelles à leur activation, à l’observateur et au budget. Les applications retirées ou planifiées ne doivent pas être annoncées en panne sur une absence de sonde.

| Route | Cycle | HTTP/TLS public | TCP LAN | API | Tunnel |
| --- | --- | --- | --- | --- | --- |
| 2fauth | active | HTTPS | déclaré | non déclarée | attendu |
| adguardhome | disabled | privé | déclaré | non déclarée | non attendu |
| affine | planned | HTTPS | déclaré | non déclarée | attendu |
| akvorado-console | disabled | privé | déclaré | non déclarée | non attendu |
| anythingllm | planned | privé | déclaré | non déclarée | non attendu |
| anythingllm-albandrieu | disabled | privé | déclaré | non déclarée | non attendu |
| autoxpose | active | privé | déclaré | non déclarée | non attendu |
| bichon | active | privé | déclaré | non déclarée | non attendu |
| clamav | active | privé | déclaré | non déclarée | non attendu |
| clickhouse | disabled | HTTPS | déclaré | non déclarée | attendu |
| code-server | disabled | privé | déclaré | non déclarée | non attendu |
| convertx | disabled | privé | déclaré | non déclarée | non attendu |
| crowdsec | active | privé | déclaré | non déclarée | non attendu |
| cyberbro | active | privé | déclaré | non déclarée | non attendu |
| ddns-updater | disabled | HTTPS | déclaré | non déclarée | attendu |
| defectdojo | active | privé | déclaré | non déclarée | non attendu |
| dependency-track | active | privé | déclaré | non déclarée | non attendu |
| dockhand | disabled | privé | déclaré | non déclarée | non attendu |
| docling | active | privé | déclaré | non déclarée | non attendu |
| domain-watchdog | active | privé | déclaré | non déclarée | non attendu |
| dozzle | disabled | privé | déclaré | non déclarée | non attendu |
| drawio | disabled | privé | déclaré | non déclarée | non attendu |
| dsomm | active | privé | déclaré | non déclarée | non attendu |
| fastapi-sample | active | HTTPS | déclaré | non déclarée | attendu |
| freshrss | active | HTTPS | déclaré | non déclarée | attendu |
| garage | active | privé | déclaré | déclarée, pas de GET explicite | non attendu |
| garage-admin | active | privé | déclaré | déclarée, pas de GET explicite | non attendu |
| garage-webui | active | HTTPS | déclaré | non déclarée | attendu |
| gatus | active | HTTPS | déclaré | GET /api/v1/endpoints/statuses | attendu |
| glances | disabled | privé | déclaré | GET /api/4/status | non attendu |
| grafana | active | HTTPS | déclaré | non déclarée | attendu |
| graylog | disabled | privé | déclaré | non déclarée | non attendu |
| heimdall | disabled | HTTPS | déclaré | non déclarée | attendu |
| hello-nginx | active | privé | déclaré | non déclarée | non attendu |
| homarr | active | HTTPS | déclaré | non déclarée | attendu |
| honeypot | active | privé | déclaré | non déclarée | non attendu |
| honeypot-public | active | HTTPS | déclaré | non déclarée | attendu |
| immich | disabled | HTTPS | déclaré | GET /api/server/ping | attendu |
| ittools | active | HTTPS | déclaré | non déclarée | attendu |
| joplin | planned | HTTPS | déclaré | non déclarée | attendu |
| karakeep | active | HTTPS | déclaré | non déclarée | attendu |
| keycloak | active | HTTPS | déclaré | non déclarée | attendu |
| langflow | active | privé | déclaré | non déclarée | non attendu |
| langfuse-web | disabled | HTTPS | déclaré | non déclarée | attendu |
| languagetool | active | HTTPS | déclaré | GET /v2/languages | attendu |
| lidarr | planned | privé | déclaré | non déclarée | non attendu |
| litellm | active | privé | déclaré | déclarée, pas de GET explicite | non attendu |
| litellm-albandrieu | active | privé | déclaré | non déclarée | non attendu |
| localai | disabled | privé | déclaré | non déclarée | non attendu |
| localai-gpu | planned | privé | déclaré | non déclarée | non attendu |
| minio | active | HTTPS | déclaré | déclarée, pas de GET explicite | attendu |
| n8n | active | HTTPS | déclaré | non déclarée | attendu |
| netalertx | planned | privé | déclaré | non déclarée | non attendu |
| netbootxyz | retired | privé | déclaré | non déclarée | non attendu |
| netbox | active | privé | déclaré | non déclarée | non attendu |
| nexus | active | HTTPS | déclaré | non déclarée | attendu |
| ntopng | active | privé | déclaré | non déclarée | non attendu |
| obsidian | active | privé | déclaré | non déclarée | non attendu |
| ollama | disabled | privé | déclaré | déclarée, pas de GET explicite | non attendu |
| ollama-gpu | disabled | privé | déclaré | non déclarée | non attendu |
| open-speed-test | retired | privé | déclaré | non déclarée | non attendu |
| open-terminal | active | privé | déclaré | non déclarée | non attendu |
| openarchiver | retired | privé | déclaré | non déclarée | non attendu |
| openrag-frontend | active | privé | déclaré | non déclarée | non attendu |
| opensearch | active | privé | déclaré | non déclarée | non attendu |
| openwebui | active | HTTPS | déclaré | non déclarée | attendu |
| paperless-ai | active | privé | déclaré | non déclarée | non attendu |
| paperless-ngx | active | privé | déclaré | non déclarée | non attendu |
| pfsense | retired | privé | déclaré | non déclarée | non attendu |
| pfsense-home | retired | privé | déclaré | non déclarée | non attendu |
| pgadmin | disabled | privé | déclaré | non déclarée | non attendu |
| pihole | active | privé | déclaré | non déclarée | non attendu |
| plumber-albandrieu | disabled | privé | déclaré | non déclarée | non attendu |
| plumber-api | active | HTTPS | déclaré | non déclarée | attendu |
| portainer | planned | privé | déclaré | non déclarée | non attendu |
| portracker | active | privé | déclaré | non déclarée | non attendu |
| postgresql | active | privé | déclaré | non déclarée | non attendu |
| prometheus | active | HTTPS | déclaré | non déclarée | attendu |
| prowlarr | planned | privé | déclaré | non déclarée | non attendu |
| pyroscope | active | privé | déclaré | non déclarée | non attendu |
| radarr | planned | privé | déclaré | non déclarée | non attendu |
| reactive-albandrieu | retired | privé | déclaré | non déclarée | non attendu |
| reactive-resume | active | HTTPS | déclaré | GET /api/health | attendu |
| redis | active | privé | déclaré | PING natif (si instance configurée) | non attendu |
| sabnzbd | planned | privé | déclaré | non déclarée | non attendu |
| scanopy | active | privé | déclaré | non déclarée | non attendu |
| scrutiny | active | HTTPS | déclaré | non déclarée | attendu |
| searxng | active | HTTPS | déclaré | non déclarée | attendu |
| sentry | disabled | privé | déclaré | non déclarée | non attendu |
| site-alban | active | HTTPS | N/A | non déclarée | N/A (externe) |
| site-bababou | active | HTTPS | N/A | non déclarée | N/A (externe) |
| sonarr | planned | privé | déclaré | non déclarée | non attendu |
| speedtest | active | privé | déclaré | non déclarée | non attendu |
| squid | active | privé | déclaré | non déclarée | non attendu |
| stirling | disabled | privé | déclaré | non déclarée | non attendu |
| stirling-albandrieu | disabled | privé | déclaré | non déclarée | non attendu |
| traefik | active | privé | déclaré | non déclarée | non attendu |
| transmission | planned | privé | déclaré | non déclarée | non attendu |
| truenas | active | HTTPS | déclaré | non déclarée | attendu |
| uptimekuma | planned | HTTPS | déclaré | non déclarée | attendu |
| vaultwarden | active | HTTPS | déclaré | non déclarée | attendu |
| wazuh-manager | active | privé | déclaré | non déclarée | non attendu |

## Réception

- Comparer les identifiants de carte sur plusieurs snapshots frais et partiels, sans réordonner sur la sévérité.
- Confirmer la sonde Redis sur l’instance effective de l’observateur ; Garage S3 nécessite une preuve S3 authentifiée en lecture seule et Garage Admin une route d’API autorisée.
- Confirmer Gatus GET JSON et la preuve TLS/HTTPS publique de chaque site Vercel ; ne pas créer une route Cloudflare ni attribuer une preuve de l’homelab au site externe.
- Vérifier que les résultats Gatus/Prometheus sont rapprochés par identité ; les séries manquantes ne doivent ni inventer du vert ni mettre un service Down.
