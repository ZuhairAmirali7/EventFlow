// Monthly cost budget with email notifications at 50 / 80 / 100 percent of the amount.
//   az deployment group create -g rg-eventflow -f infra/budget.bicep -p contactEmail=you@example.com
// A budget only NOTIFIES. It does not stop or cap spending. Scope: the resource group of the deployment.
// Status: implementation-ready, NOT yet executed. Needs permission to create budgets (Cost Management Contributor or Owner).
targetScope = 'resourceGroup'

@description('Budget name.')
param budgetName string = 'budget-eventflow'

@description('Monthly amount in the billing currency.')
param amount int = 10

@description('Notification recipient.')
param contactEmail string

@description('Budget start date, must be the first day of a month (yyyy-MM-01).')
param startDate string = utcNow('yyyy-MM-01')

var thresholds = [50, 80, 100]

resource budget 'Microsoft.Consumption/budgets@2023-05-01' = {
  name: budgetName
  properties: {
    category: 'Cost'
    amount: amount
    timeGrain: 'Monthly'
    timePeriod: {
      startDate: startDate
    }
    notifications: toObject(thresholds, t => 'actual${t}', t => {
      enabled: true
      operator: 'GreaterThanOrEqualTo'
      threshold: t
      thresholdType: 'Actual'
      contactEmails: [contactEmail]
    })
  }
}
