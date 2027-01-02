/* Every API resource of NutAPI, once. The simulation, the live query and nutapi.py read this file.
   After the first "=" it is plain JSON. `newest` is the highest minor version per v4 area whose fields were checked against the
   official Nutanix SDK (January 2027): a newer Prism is still asked in this version. Nested fields are written as a/b. */
globalThis.NutapiCatalog = {
  "newest": {"clustermgmt": 4, "dataprotection": 4, "files": 0, "lifecycle": 4, "microseg": 3, "monitoring": 3, "networking": 4, "prism": 4, "vmm": 4, "volumes": 3},
  "fields": {
    "name": ["Name", "Name"],
    "extId": ["ID", "ID"],
    "powerState": ["Status", "State"],
    "memorySizeBytes": ["RAM in Bytes", "Memory in bytes"],
    "numSockets": ["CPU-Sockel", "CPU sockets"],
    "numCoresPerSocket": ["Kerne je Sockel", "Cores per socket"],
    "host/extId": ["Host-ID", "Host ID"],
    "cluster/extId": ["Cluster-ID", "Cluster ID"],
    "key": ["Schlüssel", "Key"],
    "value": ["Wert", "Value"],
    "operationDescription": ["Vorgangsbeschreibung", "Operation description"]
  },
  "resources": {
    "vms": {"label": ["Virtuelle Maschinen", "Virtual machines"], "target": "Prism Central", "path": "/api/vmm/v4.0/ahv/config/vms", "filters": {"name": "text", "memorySizeBytes": "number", "numSockets": "number", "numCoresPerSocket": "number"}, "sort": ["name", "memorySizeBytes"], "select": ["name", "extId", "powerState", "memorySizeBytes", "numSockets", "numCoresPerSocket", "host/extId", "cluster/extId"], "columns": ["name", "powerState", "memorySizeBytes", "numSockets", "numCoresPerSocket", "extId"]},
    "clusters": {"label": ["Cluster", "Clusters"], "target": "Prism Central", "path": "/api/clustermgmt/v4.0/config/clusters", "filters": {"name": "text"}, "sort": ["name"], "select": [], "columns": ["name", "config/buildInfo/version", "nodes/numberOfNodes", "vmCount", "extId"]},
    "hosts": {"label": ["Hosts", "Hosts"], "target": "Prism Central", "path": "/api/clustermgmt/v4.0/config/hosts", "filters": {}, "sort": [], "select": [], "columns": ["hostName", "cluster/name", "blockModel", "numberOfCpuCores", "memorySizeBytes", "extId"]},
    "subnets": {"label": ["Subnetze", "Subnets"], "target": "Prism Central", "path": "/api/networking/v4.0/config/subnets", "filters": {"name": "text"}, "sort": ["name"], "select": [], "columns": ["name", "subnetType", "networkId", "ipPrefix", "clusterName"]},
    "images": {"label": ["Images", "Images"], "target": "Prism Central", "path": "/api/vmm/v4.0/content/images", "filters": {"name": "text"}, "sort": ["name"], "select": [], "columns": ["name", "type", "sizeBytes", "extId"]},
    "storage": {"label": ["Storage Container", "Storage containers"], "target": "Prism Central", "path": "/api/clustermgmt/v4.0/config/storage-containers", "filters": {"name": "text"}, "sort": ["name"], "select": [], "columns": ["name", "clusterName", "replicationFactor", "maxCapacityBytes"]},
    "categories": {"label": ["Kategorien", "Categories"], "target": "Prism Central", "path": "/api/prism/v4.0/config/categories", "filters": {"key": "text", "value": "text"}, "sort": ["key"], "select": ["key", "value", "extId"], "columns": ["key", "value", "extId"]},
    "tasks": {"label": ["Tasks", "Tasks"], "target": "Prism Central", "path": "/api/prism/v4.0/config/tasks", "filters": {"operationDescription": "text"}, "sort": ["operationDescription"], "select": [], "columns": ["operationDescription", "status", "progressPercentage", "createdTime"]},
    "alerts": {"label": ["Alerts", "Alerts"], "target": "Prism Central", "path": "/api/monitoring/v4.0/serviceability/alerts", "filters": {}, "sort": [], "select": [], "columns": ["title", "severity", "isResolved", "clusterName", "creationTime"]},
    "recovery": {"label": ["Recovery Points", "Recovery points"], "target": "Prism Central", "path": "/api/dataprotection/v4.0/config/recovery-points", "filters": {}, "sort": [], "select": [], "columns": ["name", "status", "recoveryPointType", "creationTime"]},
    "volumes": {"label": ["Volume Groups", "Volume groups"], "target": "Prism Central", "path": "/api/volumes/v4.0/config/volume-groups", "filters": {"name": "text"}, "sort": ["name"], "select": [], "columns": ["name", "sharingStatus", "usageType", "extId"]},
    "files": {"label": ["Files-Server", "File servers"], "target": "Prism Central", "path": "/api/files/v4.0/config/file-servers", "filters": {"name": "text"}, "sort": ["name"], "select": [], "columns": ["name", "extId"]},
    "policies": {"label": ["Flow Policies", "Flow policies"], "target": "Prism Central", "path": "/api/microseg/v4.0/config/policies", "filters": {}, "sort": [], "select": [], "columns": ["name", "type", "state", "lastUpdateTime"]},
    "lcm": {"label": ["LCM-Inventar", "LCM inventory"], "target": "Prism Central", "path": "/api/lifecycle/v4.0/resources/entities", "filters": {}, "sort": [], "select": [], "columns": ["entityModel", "entityVersion", "targetVersion", "entityType"]},
    "snapshots": {"label": ["VM-Snapshots (Legacy v2)", "VM snapshots (legacy v2)"], "target": "Prism Element", "path": "/api/nutanix/v2.0/snapshots/", "filters": {}, "sort": [], "select": [], "columns": ["snapshot_name"]}
  }
};
