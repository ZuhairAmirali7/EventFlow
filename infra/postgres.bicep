// Optional, separate deployment: Azure Database for PostgreSQL Flexible Server (Burstable B1ms).
//   az deployment group create -g rg-eventflow -f infra/postgres.bicep -p serverName=<globally-unique> adminPassword='...'
// Status: implementation-ready, NOT yet executed.
//
// SECURITY BOUNDARY (read this): with public access, the default firewall rule 0.0.0.0-0.0.0.0
// ("allow Azure services") admits ANY Azure-hosted client, including other tenants' resources.
// The actual protection is TLS (require_secure_transport) plus a strong password, not network
// isolation. Container Apps Consumption egress IPs are not fixed, so a tight IP allow-list is not
// practical here. This is NOT a private database. For private access use VNet integration
// (higher cost and complexity) and document the change.
targetScope = 'resourceGroup'

param location string = resourceGroup().location

@description('Globally unique server name (becomes <name>.postgres.database.azure.com).')
@minLength(3)
@maxLength(63)
param serverName string

param adminLogin string = 'efadmin'

@secure()
param adminPassword string

param databaseName string = 'eventflow'

@description('Firewall rules. Default: the special Azure-services rule (see security note above).')
param firewallRules array = [
  {
    name: 'AllowAllAzureServicesAndResourcesWithinAzureIps'
    startIpAddress: '0.0.0.0'
    endIpAddress: '0.0.0.0'
  }
]

param tags object = {
  project: 'eventflow'
  environment: 'demo'
}

resource server 'Microsoft.DBforPostgreSQL/flexibleServers@2024-08-01' = {
  name: serverName
  location: location
  tags: tags
  sku: {
    name: 'Standard_B1ms'
    tier: 'Burstable'
  }
  properties: {
    version: '16'
    administratorLogin: adminLogin
    administratorLoginPassword: adminPassword
    storage: {
      storageSizeGB: 32
    }
    backup: {
      backupRetentionDays: 7
      geoRedundantBackup: 'Disabled'
    }
    highAvailability: {
      mode: 'Disabled'
    }
    network: {
      publicNetworkAccess: 'Enabled'
    }
    authConfig: {
      activeDirectoryAuth: 'Disabled'
      passwordAuth: 'Enabled'
    }
  }
}

resource tls 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2024-08-01' = {
  parent: server
  name: 'require_secure_transport'
  properties: {
    value: 'on'
    source: 'user-override'
  }
}

resource database 'Microsoft.DBforPostgreSQL/flexibleServers/databases@2024-08-01' = {
  parent: server
  name: databaseName
  properties: {
    charset: 'UTF8'
    collation: 'en_US.utf8'
  }
  dependsOn: [tls]
}

// Firewall rules are created sequentially (the service rejects concurrent updates).
@batchSize(1)
resource rules 'Microsoft.DBforPostgreSQL/flexibleServers/firewallRules@2024-08-01' = [for rule in firewallRules: {
  parent: server
  name: rule.name
  properties: {
    startIpAddress: rule.startIpAddress
    endIpAddress: rule.endIpAddress
  }
  dependsOn: [database]
}]

output host string = server.properties.fullyQualifiedDomainName
output databaseName string = database.name
