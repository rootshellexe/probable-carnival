# Long-lived Resources

This document lists manually created or long-lived AWS resources that are not managed by CI/CD preview workflows. These resources should have the full tag set applied manually at creation time.

## Instance: instance-1-hackathon

| Property | Value |
|---|---|
| **Instance ID** | `i-02f22a9ded6754565` |
| **Name** | `instance-1-hackathon` |
| **Region** | `ap-south-1` |
| **Instance Type** | `t3.micro` |
| **Environment** | `dev` (or `preview` if used for a specific PR) |
| **Owner** | `rootshellexe` |
| **Managed By** | `manual` |
| **Repo** | `rootshellexe/probable-carnival` |
| **Purpose** | Hackathon/demo instance created manually |

### Required Tags (applied by hand in the AWS console)

```json
{
  "Name": "instance-1-hackathon",
  "repo": "rootshellexe/probable-carnival",
  "env": "dev",
  "owner": "rootshellexe",
  "managed-by": "manual"
}
```

If this instance serves a specific PR, also add:
- `pr`: `<PR number>` (digits only)
- `branch`: `<head branch name>`
- `created-by-run`: `<GitHub run ID if applicable>`

### Notes

- This instance was created manually before the CloudReaper agent guide was established.
- Per section 8 of the guide, manually created resources should have the full tag set applied by hand in the console and be listed in this document.
- If this instance is no longer needed, it should be terminated manually and removed from this list.