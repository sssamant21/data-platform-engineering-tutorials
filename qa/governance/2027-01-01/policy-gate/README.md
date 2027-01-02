# Publication policy link check — proposed 2027-01-01

Live GET snapshot: 850 inventoried HTML files, all HTTP 200. Policy check passed 849 reading/homepage routes and verified that the root policy exists. The policy document itself is not required to link to itself. The baseline preserves known paths; the checker also discovers new routes matching the maintained tutorial layouts.

Locally removed the policy link from one real downloaded page and verified failure. The live site was not modified by this negative test. Unit tests: 4 passing. Workflow YAML parsed locally; GitHub Actions execution is pending.

Scope: the 1,305 core reading routes, 276 supplemental routes, and 15 homepage/policy support routes across both repositories. Unlisted auxiliary static files and legacy redirects are not covered. This is an HTML link/route check, not a rights, originality or accessibility certification. The 615 previously unverified external references remain in the prior audit reports for periodic review.

Data Platform checks the generated artifact before upload, so a failed check prevents its deploy job. The existing deployment and attribution workflow structure and access controls remain unchanged.
