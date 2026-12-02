// Stream the subscription Azure Activity log into the existing EventFlow workspace
// (AzureActivity table). Azure Activity is a FREE data source in Log Analytics and Sentinel.
//   az deployment sub create -l centralindia -f infra/security/activity-log.bicep -p workspaceId=<id>
targetScope = 'subscription'

@description('Resource ID of log-eventflow.')
param workspaceId string

resource activityToWorkspace 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'activity-to-log-eventflow'
  properties: {
    workspaceId: workspaceId
    logs: [
      { category: 'Administrative', enabled: true }
      { category: 'Security', enabled: true }
      { category: 'Policy', enabled: true }
    ]
  }
}
