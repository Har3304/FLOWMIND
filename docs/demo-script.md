# 90-second sales demo

Start: `docker compose up --build` or `scripts/setup.sh`, open http://localhost:8000. Everything shown is synthetic and computed live.

| Time | Do | Say |
|---|---|---|
| 0:00 | Click **Open the demo** | "A hundred orders, loaded through the same import as your own file." |
| 0:10 | Point at the five figures | "Twenty of a hundred orders go through approval twice. That's 120 approvals and 960 case-hours inside the loop. Each number says whether it was counted, calculated or estimated." |
| 0:25 | Drag **Share of extra wait removed** to 25%, **Run with this assumption** | "Change the assumption, and the seven checks run again — 240 instead of 480. The observed 960 never moves. Approval stays mandatory." |
| 0:40 | **Process map** → click the dashed loop | "Here are the twenty cases behind it, anonymised, with where each one waited." |
| 0:55 | Back to **Decision lab** → **Load a synthetic later period and compare** | "A month later: we projected 36 hours per case, the log shows 30. The error is stored, with the reasons it might not be the change." |
| 1:10 | **Ask** → "What could make this estimate wrong?" | "Answers come from this run's evidence and link to it." |
| 1:20 | **Meeting brief** | "One page to take into the room. It says what is not claimed: no labour hours, no savings." |

Do not say: that it is faster or better than Celonis or Microsoft (not tested), or that the loop costs money (not measured).
