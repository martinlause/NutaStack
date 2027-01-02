# NutaDoc: data sources, fallback and schedules

NutaDoc only reads. It uses `GET` and, for the list calls of the v3 API, `POST .../list`.

## API v4 first, then the old API

Every query goes to API v4 first. If it does not answer (not available, refused, server error, timeout, a web page instead of data), NutaDoc asks the old API for the same data.

| With fallback | Only in API v4 |
| --- | --- |
| Clusters, hosts, disks, network cards, storage pools and containers | STIG results, security profile, certificate list, state of the system passwords |
| Prism Central, categories, LCM versions, licences | Health score and switched-off checks |
| Subnets, VPCs, names of the virtual switches | Uplink bonds of the virtual switches |
| VMs, images, volume groups, Kubernetes nodes | Objects, Files, affinity rules |
| Flow policies, protection rules, recovery plans | Backup targets of Prism Central, audit log |
| Alerts, events, mail, SNMP, login settings | |

The report names the API version that answered. NDB has its own server, its own login and its own API.

## Demo document

"Demo document" opens a complete example: a fictitious customer with three Nutanix clusters, or a VMware environment.
Every chapter has data, and the changes of the last three months are included. All names and addresses are invented,
and the dates move along with today. The data is in `nutadoc/app/demo/`; the checks use the same data.

## Document automatically

Collect once, then create a schedule below the finished document. NutaDoc collects every night or every week, compares with the state before, and keeps the document ready with your texts.

- States are stored unencrypted in the data folder (`nutadoc-automatik`), readable only by the owner. They contain no passwords. Delete a schedule to delete its states.
- The password stays in memory. In the desktop app it can also go to the keychain of the computer. In the container it must be entered again after a restart.
- A missed run is made up for after the start. A failed run is repeated after an hour, at most three times.
- An area that could not be read is shown as a gap, not as a removal.
- The first state is always kept, because the document compares with it.

NutaDoc without NutaStack has no schedules, unless `NUTADOC_WATCH_DIR` names a folder.

## Texts by NutaLLM

The button shows the exact request first. Names and addresses in it are replaced by placeholders. It is sent only after a click on "Send", to the AI connection set up in NutaStack.
