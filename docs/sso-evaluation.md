# Enterprise identity and single sign-on — evaluation (not implemented)

**Current state.** Opaque bearer tokens, stored hashed, with expiry (30 days; demo 24 hours), rotation, self-revocation, member removal, per-client failed-sign-in limiting and an audit log. This is adequate for a demonstration and a small supervised trial. It is **not** enterprise identity.

**What a pilot with a real organisation would normally require**
| Need | Why | Fit with the current design |
|---|---|---|
| OpenID Connect sign-in (Microsoft Entra ID, Okta, Google) | No separate credentials; central off-boarding | `current_user` is the single seam: validate an ID token (issuer, audience, signature, expiry) and map `sub` to a `User`. Membership and roles stay as they are |
| Group-to-role mapping | Roles managed by the customer's directory | Map a claim to viewer / presenter / analyst / reviewer / admin per workspace |
| SAML 2.0 | Some organisations have no OIDC | Larger effort; usually via an identity broker |
| SCIM provisioning | Automatic removal of leavers | New endpoint set; maps onto the existing member removal |
| MFA | Usually enforced by the identity provider | No change in FLOWMIND |
| Session cookies with CSRF protection instead of tokens in `sessionStorage` | Token theft through script injection | Requires same-site cookies and CSRF tokens; moderate change to `api.ts` |

**Recommendation.** Decide per pilot. If the pilot runs on the buyer's network with their staff, OIDC is the first requirement and should be built and tested before real data is loaded. Nothing here has been implemented or tested; no effort estimate is given because there is no grounded basis for one.
