# Arena UI direction

## Surface and mode
Existing signed-in React web workspace; Operate mode. This is a redesign of the current application, so preserve actual API contracts, records, permissions, and workflow behavior.

## Direction
The first viewport centers on one connected view. Stored OWASP categories feed the total from the left. The outer ring encodes severity and the inner ring shows the reported remediation rate. The legend on the right lets the user select a severity to read its count and share. A connector represents membership in the overall total. The analytics response has no category-by-severity cross-tabulation.

Show up to six source rows. For longer lists, combine the remainder in the sixth row and link to the complete analytics breakdown. Keep unclassified findings visible. On narrow screens, stack sources and severity under the total and omit the connectors.

Use the navy workspace, thin dividers, Inter for controls and tabular numbers, and JetBrains Mono for technical values. Keep the assessment list and quick actions visually secondary. Use rows for reports, scenarios and comparisons. Open a separate detail column only when a finding is selected.

## Confirmed interaction decisions
- The dashboard is led by stored assessment findings and severity.
- Keep requested navigation labels visible; show honest unavailable states where no supporting backend feature exists.
- The desktop rail collapses to a labeled icon strip. Mobile navigation uses a modal drawer.
- Training, assessments, reports, validation, and analysis continue to use the existing Arena APIs.

## Build path
Code-led. The requested work is an existing application-screen redesign; no local reference screenshot asset was available for a comp comparison.

## Honest limitations
Attack-path correlation is not implemented by the backend. Profile preference editing is also unavailable. Exposure categories and statistics are shown only when supported by stored analytics and finding records; no security score or synthetic event stream is invented.
