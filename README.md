# terraform-cloud-run-action

GitHub action for triggering Terraform Cloud runs

For workspaces that have left HCP Terraform (currently `control-plane-apps-dev`), the action skips all HCP Terraform calls and lists the requested variables in the job summary without setting them.

Workflow with the action usage example:

```
jobs:
  release:
    steps:
    # ...
    - name: Deploy
      uses: neuro-inc/terraform-cloud-run-action@v24.7.0
      with:
        token: ${{ secrets.TF_API_TOKEN }}
        workspace: control-plane-dev
        variables:
          service_version=1.2.3
```


Arguments:

`token` -- secret Terraform Cloud token, pass: `${{ secrets.TF_API_TOKEN }}`.
`organization` -- Name of the Terraform Cloud organization, default: apolo-us.
`workspace` -- Name of the Terraform Cloud workspace.
`variables` -- Terraform Cloud workspace variables. Variables must exist in Terraform Cloud. Multiple variables can be passed, each on a separate line.
