// EventFlow security extension: Microsoft Sentinel (SIEM) + Logic Apps playbook (SOAR).
//
// Deploys into the EXISTING resource group and Log Analytics workspace created by infra/main.bicep.
// It does not create another workspace and does not touch the Container App.
//
//   az deployment group what-if -g rg-eventflow -f infra/security/sentinel.bicep -p @infra/security/sentinel.parameters.json
//   az deployment group create  -g rg-eventflow -f infra/security/sentinel.bicep -p @infra/security/sentinel.parameters.json
//
// Cost notes (docs/security/SECURITY_COST_REPORT.md): Sentinel free trial = 10 GB/day for 31 days,
// then pay-as-you-go per GB analysed. Logic Apps Consumption bills per action. No Defender plans,
// no premium/enterprise connectors.

@description('Existing Log Analytics workspace (from infra/main.bicep).')
param workspaceName string = 'log-eventflow'

@description('Region for the playbook, connections and workbook. Must be the workspace region and an Azure for Students allowed region (rg-eventflow itself is registered in southeastasia, which the subscription policy does not allow for new resources).')
param location string = 'centralindia'

@description('Container App name the detections are scoped to (informational; the KQL files hard-code ca-eventflow).')
param containerAppName string = 'ca-eventflow'

@description('Mailbox that receives security notifications.')
param notificationEmail string

@description('Object ID of the "Azure Security Insights" service principal (appId 98785600-1bb7-4fb9-b9fa-19afe2c8a360) in this tenant. Needed so Sentinel automation rules may run the playbook.')
param sentinelServicePrincipalObjectId string

@description('Enable Sentinel on the workspace (onboardingStates). Set false if already onboarded through the portal.')
param onboardSentinel bool = true

@description('Create analytics rules enabled. Keep false for a first what-if/validation deployment.')
param rulesEnabled bool = true

var playbookName = 'pb-eventflow-incident-response'
var o365ConnectionName = 'office365-eventflow'
var sentinelConnectionName = 'azuresentinel-eventflow'

// Stable rule IDs (GUIDs) so redeployments update in place.
var ruleBruteForceId = guid(resourceGroup().id, workspaceName, 'eventflow-rule-bruteforce')
var ruleAdminAccessId = guid(resourceGroup().id, workspaceName, 'eventflow-rule-adminaccess')
var ruleInfraChangeId = guid(resourceGroup().id, workspaceName, 'eventflow-rule-infrachange')
var automationRuleId = guid(resourceGroup().id, workspaceName, 'eventflow-automation-playbook')

// Built-in role definition IDs (verified with `az role definition list`).
var sentinelResponderRoleId = '3e150937-b8fe-4cfb-8069-0eaf05ecd056'
var sentinelAutomationContributorRoleId = 'f4c81013-99ee-4d62-a7ee-b3f1f648599a'

resource workspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = {
  name: workspaceName
}

// ------------------------------------------------------------------ SIEM: enable Microsoft Sentinel
resource onboarding 'Microsoft.SecurityInsights/onboardingStates@2024-09-01' = if (onboardSentinel) {
  scope: workspace
  name: 'default'
  properties: {}
}

// ------------------------------------------------------------------ analytics rules
resource ruleBruteForce 'Microsoft.SecurityInsights/alertRules@2024-09-01' = {
  scope: workspace
  name: ruleBruteForceId
  kind: 'Scheduled'
  dependsOn: [onboarding]
  properties: {
    displayName: 'EventFlow - Potential brute-force authentication attack'
    description: 'Five or more failed EventFlow logins from the same source IP within five minutes (application security events from ${containerAppName}). The source IP is resolved by the app from the X-Forwarded-For entry appended by Container Apps ingress, so it cannot be spoofed by the client. Threshold sits below the app login rate limit (10 attempts/60 s per IP and account) so attacks are detected before and while they are throttled.'
    severity: 'High'
    enabled: rulesEnabled
    query: loadTextContent('kql/brute-force-authentication.kql')
    queryFrequency: 'PT5M'
    queryPeriod: 'PT15M'
    triggerOperator: 'GreaterThan'
    triggerThreshold: 0
    suppressionEnabled: false
    suppressionDuration: 'PT1H'
    tactics: ['CredentialAccess']
    techniques: ['T1110']
    eventGroupingSettings: { aggregationKind: 'AlertPerResult' }
    alertDetailsOverride: {
      alertDisplayNameFormat: 'EventFlow brute-force: {{FailedAttempts}} failed logins from {{SourceIp}}'
      alertDescriptionFormat: '{{FailedAttempts}} failed EventFlow login attempts from {{SourceIp}} on {{Endpoint}} (5 or more within 5 minutes).'
    }
    customDetails: {
      FailedAttempts: 'FailedAttempts'
      RateLimited: 'RateLimitedAttempts'
      TargetedAccounts: 'TargetedAccounts'
      Endpoint: 'Endpoint'
    }
    entityMappings: [
      { entityType: 'IP', fieldMappings: [{ identifier: 'Address', columnName: 'SourceIp' }] }
      { entityType: 'AzureResource', fieldMappings: [{ identifier: 'ResourceId', columnName: 'ResourceId' }] }
    ]
    incidentConfiguration: {
      createIncident: true
      groupingConfiguration: {
        enabled: true
        reopenClosedIncident: false
        lookbackDuration: 'PT1H'
        matchingMethod: 'Selected'
        groupByEntities: ['IP']
        groupByAlertDetails: []
        groupByCustomDetails: []
      }
    }
  }
}

resource ruleAdminAccess 'Microsoft.SecurityInsights/alertRules@2024-09-01' = {
  scope: workspace
  name: ruleAdminAccessId
  kind: 'Scheduled'
  dependsOn: [onboarding]
  properties: {
    displayName: 'EventFlow - Repeated unauthorized administrative access'
    description: 'An authenticated EventFlow user without the admin role was denied access to an admin-only endpoint three or more times within ten minutes. Based on the application authorization decision (authz.admin_denied), not on raw HTTP 403 responses.'
    severity: 'Medium'
    enabled: rulesEnabled
    query: loadTextContent('kql/unauthorized-admin-access.kql')
    queryFrequency: 'PT5M'
    queryPeriod: 'PT20M'
    triggerOperator: 'GreaterThan'
    triggerThreshold: 0
    suppressionEnabled: false
    suppressionDuration: 'PT1H'
    tactics: ['PrivilegeEscalation']
    techniques: ['T1078']
    eventGroupingSettings: { aggregationKind: 'AlertPerResult' }
    alertDetailsOverride: {
      alertDisplayNameFormat: 'EventFlow admin access denied {{DeniedAttempts}} times for {{AccountName}}'
      alertDescriptionFormat: 'EventFlow user {{AccountName}} was denied {{DeniedAttempts}} times on admin endpoint {{Endpoint}}.'
    }
    customDetails: {
      DeniedAttempts: 'DeniedAttempts'
      UserRole: 'UserRole'
      Endpoint: 'Endpoint'
    }
    entityMappings: [
      { entityType: 'Account', fieldMappings: [{ identifier: 'Name', columnName: 'AccountName' }] }
      { entityType: 'IP', fieldMappings: [{ identifier: 'Address', columnName: 'SourceIp' }] }
      { entityType: 'AzureResource', fieldMappings: [{ identifier: 'ResourceId', columnName: 'ResourceId' }] }
    ]
    incidentConfiguration: {
      createIncident: true
      groupingConfiguration: {
        enabled: true
        reopenClosedIncident: false
        lookbackDuration: 'PT1H'
        matchingMethod: 'Selected'
        groupByEntities: ['Account']
        groupByAlertDetails: []
        groupByCustomDetails: []
      }
    }
  }
}

resource ruleInfraChange 'Microsoft.SecurityInsights/alertRules@2024-09-01' = {
  scope: workspace
  name: ruleInfraChangeId
  kind: 'Scheduled'
  dependsOn: [onboarding]
  properties: {
    displayName: 'EventFlow - Sensitive Azure infrastructure change'
    description: 'Security-relevant Azure control-plane change: role assignment created/deleted in the EventFlow subscription, or managed identity, Container Apps secret/auth configuration, workspace key or diagnostic/Sentinel configuration change in rg-eventflow. Ordinary deployments (containerApps/write) are excluded. Review whether the change was planned.'
    severity: 'Medium'
    enabled: rulesEnabled
    query: loadTextContent('kql/sensitive-infrastructure-change.kql')
    queryFrequency: 'PT15M'
    queryPeriod: 'PT30M'
    triggerOperator: 'GreaterThan'
    triggerThreshold: 0
    suppressionEnabled: false
    suppressionDuration: 'PT1H'
    tactics: ['Persistence', 'PrivilegeEscalation']
    techniques: ['T1098']
    eventGroupingSettings: { aggregationKind: 'AlertPerResult' }
    alertDetailsOverride: {
      alertDisplayNameFormat: 'EventFlow infrastructure change: {{Operation}}'
      alertDescriptionFormat: '{{Caller}} performed {{Operation}} on {{ResourceId}}.'
    }
    customDetails: {
      Operation: 'Operation'
      OperationCount: 'OperationCount'
      ResourceGroup: 'ResourceGroup'
    }
    entityMappings: [
      { entityType: 'Account', fieldMappings: [{ identifier: 'FullName', columnName: 'Caller' }] }
      { entityType: 'IP', fieldMappings: [{ identifier: 'Address', columnName: 'CallerIpAddress' }] }
      { entityType: 'AzureResource', fieldMappings: [{ identifier: 'ResourceId', columnName: 'ResourceId' }] }
    ]
    incidentConfiguration: {
      createIncident: true
      groupingConfiguration: {
        enabled: true
        reopenClosedIncident: false
        lookbackDuration: 'PT5H'
        matchingMethod: 'Selected'
        groupByEntities: ['Account']
        groupByAlertDetails: []
        groupByCustomDetails: []
      }
    }
  }
}

// ------------------------------------------------------------------ SOAR: API connections
// Microsoft Sentinel connector, authenticated with the playbook's managed identity (no secrets).
resource sentinelConnection 'Microsoft.Web/connections@2016-06-01' = {
  name: sentinelConnectionName
  location: location
  kind: 'V1'
  properties: {
    displayName: 'EventFlow playbook - Microsoft Sentinel (managed identity)'
    parameterValueType: 'Alternative'
    api: {
      id: subscriptionResourceId('Microsoft.Web/locations/managedApis', location, 'azuresentinel')
    }
  }
}

// Office 365 Outlook (standard connector). Must be authorised ONCE by a human in the portal
// (API connection > Edit API connection > Authorize). See docs/security/CHROME_AGENT_HANDOFF.md.
resource o365Connection 'Microsoft.Web/connections@2016-06-01' = {
  name: o365ConnectionName
  location: location
  properties: {
    displayName: 'EventFlow playbook - Office 365 Outlook (security notifications)'
    api: {
      id: subscriptionResourceId('Microsoft.Web/locations/managedApis', location, 'office365')
    }
  }
}

// ------------------------------------------------------------------ SOAR: playbook
resource playbook 'Microsoft.Logic/workflows@2019-05-01' = {
  name: playbookName
  location: location
  identity: { type: 'SystemAssigned' }
  tags: {
    'hidden-SentinelTemplateName': 'EventFlow-IncidentResponse'
    project: 'eventflow'
  }
  properties: {
    state: 'Enabled'
    definition: loadJsonContent('playbook/workflow.json')
    parameters: {
      '$connections': {
        value: {
          azuresentinel: {
            connectionId: sentinelConnection.id
            connectionName: sentinelConnection.name
            id: sentinelConnection.properties.api.id
            connectionProperties: {
              authentication: { type: 'ManagedServiceIdentity' }
            }
          }
          office365: {
            connectionId: o365Connection.id
            connectionName: o365Connection.name
            id: o365Connection.properties.api.id
          }
        }
      }
      notificationEmail: { value: notificationEmail }
      ruleBruteForceId: { value: ruleBruteForceId }
      ruleAdminAccessId: { value: ruleAdminAccessId }
      ruleInfraChangeId: { value: ruleInfraChangeId }
    }
  }
}

// Least privilege: the playbook identity may read/update incidents and add comments on THIS
// workspace only (Microsoft Sentinel Responder), nothing else.
resource playbookResponder 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: workspace
  name: guid(workspace.id, playbook.id, sentinelResponderRoleId)
  properties: {
    principalId: playbook.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', sentinelResponderRoleId)
    description: 'EventFlow SOAR playbook: update incidents, add comments (workspace scope only)'
  }
}

// Sentinel itself needs permission to trigger playbooks in this resource group.
resource sentinelRunsPlaybooks 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(resourceGroup().id, sentinelServicePrincipalObjectId, sentinelAutomationContributorRoleId)
  properties: {
    principalId: sentinelServicePrincipalObjectId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', sentinelAutomationContributorRoleId)
    description: 'Allow Microsoft Sentinel automation rules to run playbooks in rg-eventflow'
  }
}

// Run history -> workspace (playbook execution results for the security workbook).
resource playbookDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  scope: playbook
  name: 'to-log-eventflow'
  properties: {
    workspaceId: workspace.id
    logs: [{ category: 'WorkflowRuntime', enabled: true }]
  }
}

// ------------------------------------------------------------------ automation rule
// Fires only when an incident is CREATED (never on update), so the playbook's own incident
// updates cannot re-trigger it (no automation loop).
resource automationRule 'Microsoft.SecurityInsights/automationRules@2024-09-01' = {
  scope: workspace
  name: automationRuleId
  dependsOn: [sentinelRunsPlaybooks, playbookResponder]
  properties: {
    displayName: 'EventFlow - run incident response playbook'
    order: 1
    triggeringLogic: {
      isEnabled: true
      triggersOn: 'Incidents'
      triggersWhen: 'Created'
      conditions: [
        {
          conditionType: 'Property'
          conditionProperties: {
            propertyName: 'IncidentRelatedAnalyticRuleIds'
            operator: 'Contains'
            propertyValues: [ruleBruteForce.id, ruleAdminAccess.id, ruleInfraChange.id]
          }
        }
      ]
    }
    actions: [
      {
        order: 1
        actionType: 'RunPlaybook'
        actionConfiguration: {
          logicAppResourceId: playbook.id
          tenantId: subscription().tenantId
        }
      }
    ]
  }
}

// ------------------------------------------------------------------ workbook
resource workbook 'Microsoft.Insights/workbooks@2023-06-01' = {
  name: guid(resourceGroup().id, 'eventflow-security-workbook')
  location: location
  kind: 'shared'
  properties: {
    displayName: 'EventFlow Security Overview (SIEM/SOAR)'
    category: 'sentinel'
    sourceId: workspace.id
    serializedData: loadTextContent('workbook/security-workbook.json')
  }
}

output ruleIds object = {
  bruteForce: ruleBruteForce.id
  adminAccess: ruleAdminAccess.id
  infraChange: ruleInfraChange.id
}
output playbookId string = playbook.id
output playbookPrincipalId string = playbook.identity.principalId
output o365ConnectionId string = o365Connection.id
