# Access control and approval checklist

## Who can do what
| Action | Supplier | Procurement | Approver |
|---|---|---|---|
| Submit documents | own only | yes | no |
| View record | own only, masked | all, masked | all, full |
| See exception queue | no | yes | yes |
| Recommend | no | yes | no |
| Approve or reject | no | no | yes |

## Before approval (enforced in code)
- [ ] Status is PENDING_REVIEW
- [ ] Checklist re-run today shows no issues
- [ ] Procurement has recommended the supplier
- [ ] Approver is a different person from the recommender
- [ ] Approver confirms the originals were verified
- [ ] A written reason of 10+ characters is recorded

## Approver's manual checks (done by a person)
- [ ] Compare each original with the extracted values
- [ ] Confirm the bank account by phoning a known contact
- [ ] Check the GSTIN on the official GST portal

## Limits of this demo (needed before real use)
- Shared demo password and fixed salt; use SSO and MFA.
- Records and uploads are not encrypted at rest.
- Anyone with file system access can bypass the roles.
- The audit hash chain detects edits, not deletion of the latest lines or a full rewrite.
- With AI_MODE=claude, document text is sent to the Anthropic API. Use synthetic data only.
