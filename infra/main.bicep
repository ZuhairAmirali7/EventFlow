// EventFlow on Azure Container Apps (Consumption plan).
// Deploy: az deployment group create -g rg-eventflow -f infra/main.bicep -p containerImage=<image> databaseUrl=... jwtSecret=...
// Status: implementation-ready, NOT yet executed against a real subscription.
targetScope = 'resourceGroup'

@description('Azure region. Defaults to the resource group location.')
param location string = resourceGroup().location

@description('Prefix used to name resources: cae-<prefix>, ca-<prefix>, log-<prefix>.')
@minLength(3)
@maxLength(20)
param namePrefix string = 'eventflow'

@description('Full image reference, ideally pinned by digest, e.g. docker.io/user/eventflow@sha256:...')
param containerImage string

@description('Value reported by /api/system/info (APP_VERSION).')
param appVersion string = '0.1.0'

@minValue(0)
@maxValue(10)
@description('Mandatory Task 14 setting: minimum replicas 0 (scale to zero).')
param minReplicas int = 0

@minValue(1)
@maxValue(10)
param maxReplicas int = 5

@description('vCPU per replica. Task 14 requires 0.25. Valid Consumption combinations pair 0.25 with 0.5Gi.')
param cpu string = '0.25'

@description('Memory per replica. Task 14 requires 0.5Gi.')
param memory string = '0.5Gi'

@description('HTTP scale rule: concurrent requests per replica (string, as the API expects).')
param concurrentRequests string = '10'

@allowed(['Single', 'Multiple'])
@description('Single for baseline, Multiple for canary / traffic-splitting exercises.')
param revisionMode string = 'Single'

@description('Optional revision suffix (lowercase letters, digits, hyphen). Empty lets Azure generate one.')
param revisionSuffix string = ''

@description('Create a Log Analytics workspace and send console/system logs to it.')
param enableLogAnalytics bool = true

@minValue(30)
@maxValue(730)
@description('Log Analytics retention in days (30 is the minimum for PerGB2018 workspaces).')
param logRetentionDays int = 30

@description('Daily ingestion cap in GB for the workspace (cost guard). Data over the cap is dropped for the day.')
param logDailyQuotaGb string = '0.5'

@secure()
@description('SQLAlchemy URL, e.g. postgresql+psycopg://user:pass@host:5432/eventflow?sslmode=require')
param databaseUrl string

@secure()
@description('JWT signing secret (long random string).')
param jwtSecret string

@description('When non-empty, create an email action group and a 5xx metric alert.')
param alertEmail string = ''

param tags object = {
  project: 'eventflow'
  environment: 'demo'
}

var environmentName = 'cae-${namePrefix}'
var appName = 'ca-${namePrefix}'
var workspaceName = 'log-${namePrefix}'
// Built-in role: Monitoring Reader.
var monitoringReaderRoleId = '43d0d8ad-25c7-4714-9337-8ba259a9fe05'
// Built from the name (not a reference to the app) to avoid a circular dependency
// between the app's environment variables and its own identity/resource.
var appResourceId = resourceId('Microsoft.App/containerApps', appName)

resource workspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' = if (enableLogAnalytics) {
  name: workspaceName
  location: location
  tags: tags
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: logRetentionDays
    workspaceCapping: {
      dailyQuotaGb: json(logDailyQuotaGb)
    }
  }
}

resource environment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: environmentName
  location: location
  tags: tags
  properties: {
    // No workloadProfiles block: the default Consumption-only environment is created.
    appLogsConfiguration: enableLogAnalytics ? {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: workspace!.properties.customerId
        sharedKey: workspace!.listKeys().primarySharedKey
      }
    } : null
  }
}

resource app 'Microsoft.App/containerApps@2024-03-01' = {
  name: appName
  location: location
  tags: tags
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    managedEnvironmentId: environment.id
    configuration: {
      activeRevisionsMode: revisionMode
      ingress: {
        external: true
        targetPort: 8080
        transport: 'auto'
        allowInsecure: false
        traffic: [
          {
            latestRevision: true
            weight: 100
          }
        ]
      }
      secrets: [
        {
          name: 'database-url'
          value: databaseUrl
        }
        {
          name: 'jwt-secret'
          value: jwtSecret
        }
      ]
    }
    template: {
      revisionSuffix: empty(revisionSuffix) ? null : revisionSuffix
      containers: [
        {
          name: 'eventflow'
          image: containerImage
          resources: {
            cpu: json(cpu)
            memory: memory
          }
          env: [
            { name: 'APP_ENV', value: 'demo' }
            { name: 'APP_VERSION', value: appVersion }
            { name: 'LOG_LEVEL', value: 'info' }
            { name: 'DATABASE_URL', secretRef: 'database-url' }
            { name: 'JWT_SECRET', secretRef: 'jwt-secret' }
            { name: 'AZURE_METRICS_RESOURCE_ID', value: appResourceId }
            // Container Apps ingress appends the real client IP to X-Forwarded-For (1 trusted hop).
            // Used for security logging / login rate limiting (backend/app/client_ip.py).
            { name: 'TRUSTED_PROXY_HOPS', value: '1' }
          ]
          probes: [
            {
              type: 'Startup'
              httpGet: {
                path: '/health/live'
                port: 8080
              }
              initialDelaySeconds: 2
              periodSeconds: 3
              failureThreshold: 20
              timeoutSeconds: 2
            }
            {
              type: 'Liveness'
              httpGet: {
                path: '/health/live'
                port: 8080
              }
              periodSeconds: 10
              failureThreshold: 3
              timeoutSeconds: 2
            }
            {
              type: 'Readiness'
              httpGet: {
                path: '/health/ready'
                port: 8080
              }
              periodSeconds: 10
              failureThreshold: 3
              timeoutSeconds: 3
            }
          ]
        }
      ]
      scale: {
        minReplicas: minReplicas
        maxReplicas: maxReplicas
        rules: [
          {
            name: 'http-concurrency'
            http: {
              metadata: {
                concurrentRequests: concurrentRequests
              }
            }
          }
        ]
      }
    }
  }
}

// The app's managed identity may read Azure Monitor metrics of the container app itself, nothing else.
resource appForRole 'Microsoft.App/containerApps@2024-03-01' existing = {
  name: appName
  dependsOn: [app]
}

resource monitoringReader 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(appResourceId, app.name, monitoringReaderRoleId)
  scope: appForRole
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', monitoringReaderRoleId)
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

resource actionGroup 'Microsoft.Insights/actionGroups@2023-01-01' = if (!empty(alertEmail)) {
  name: 'ag-${namePrefix}'
  location: 'global'
  tags: tags
  properties: {
    groupShortName: take('ef${namePrefix}', 12)
    enabled: true
    emailReceivers: [
      {
        name: 'owner'
        emailAddress: alertEmail
        useCommonAlertSchema: true
      }
    ]
  }
}

// NOTE: verify the metric and dimension names in the portal (Monitor > Metrics > Container App)
// before relying on this alert. Documented names at time of writing: metric "Requests"
// (portal: "Requests"), dimension "statusCodeCategory" with values 2xx/3xx/4xx/5xx.
resource errorAlert 'Microsoft.Insights/metricAlerts@2018-03-01' = if (!empty(alertEmail)) {
  name: 'alert-${namePrefix}-5xx'
  location: 'global'
  tags: tags
  properties: {
    description: 'More than 10 HTTP 5xx responses in 5 minutes.'
    severity: 2
    enabled: true
    scopes: [appResourceId]
    evaluationFrequency: 'PT1M'
    windowSize: 'PT5M'
    autoMitigate: true
    criteria: {
      'odata.type': 'Microsoft.Azure.Monitor.SingleResourceMultipleMetricCriteria'
      allOf: [
        {
          name: 'Http5xx'
          criterionType: 'StaticThresholdCriterion'
          metricNamespace: 'microsoft.app/containerapps'
          metricName: 'Requests'
          dimensions: [
            {
              name: 'statusCodeCategory'
              operator: 'Include'
              values: ['5xx']
            }
          ]
          operator: 'GreaterThan'
          threshold: 10
          timeAggregation: 'Total'
        }
      ]
    }
    actions: [
      {
        actionGroupId: actionGroup.id
      }
    ]
  }
  dependsOn: [app]
}

output fqdn string = app.properties.configuration.ingress.fqdn
output appName string = app.name
output environmentName string = environment.name
output principalId string = app.identity.principalId
output latestRevisionName string = app.properties.latestRevisionName
