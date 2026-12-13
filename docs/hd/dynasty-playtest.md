# Dynasty playtest · December 13, 2026

**Checkpoint only.** Three consecutive seasons finished in one LSU career. The test tab closed during the third offseason. The cause is unknown. The ten-season test remains incomplete.

The Form26 web build ran at 1280 × 720 in headless Chrome using the local US disc and a separate, freshly formatted card. Controller inputs drove the game menus. The game simulated the games and handled offseason recruiting. Coach contracts were off. A native save survived a cold reload in Year 1. The player applied the 2026 alignment in Week 1 and refreshed automatically in Years 2 and 3. Each year, the tester accepted the Week 16 matchup corrections and started the playoff before simulating all bowls.

| Year | Scheduled games | LSU regular season | SEC | Title games corrected | SEC final | LSU postseason | Playoff final (P11) |
|---|---:|---|---|---:|---|---|---|
| 1 | 763 | 9–3 | 6–3 | 3 | Alabama 44–25 Texas | Beat Maryland 41–10 | Alabama 34–31 Miami |
| 2 | 767 | 5–7 | 3–6 | 2 | Arkansas 38–14 Alabama | No bowl | Virginia Tech 31–28 Clemson |
| 3 | 756 | 4–8 | 2–7 | 4 | Alabama 42–10 Auburn | No bowl | Alabama 28–9 Texas |

## Issues to reproduce

- In Year 3, simulate all bowls, then open the bracket. The calendar reaches week 23. The web view rejects the completed bracket and labels standings as regular season. All eleven playoff scores were present in the schedule. Weekly Schedule shows P11 in week 21 with Birmingham Bowl branding, then labels Texas A&M versus Temple in week 22 as the national championship. Check the native title slot when it moves and verify the champion recorded in career history. The last column above reports the playoff result only.
- The original bowl notice can precede reassignment. LSU initially drew Ohio State in Year 1 and received a Hawai‘i Bowl notice in Year 2. Check the schedule again after starting the playoff.
- Native schedules retain legacy dates and division headings such as SEC (West). Check the web standings for the updated grouping.
- A separate three-minute gameplay test after quick load averaged 59.81 updates per second, with a low of 46 in a rolling second and seven audio gaps totaling about 447 ms. It failed the cadence check.
