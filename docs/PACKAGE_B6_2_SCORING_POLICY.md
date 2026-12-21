# B6.2 — Experimental scoring policy internal-1

Specified before implementation. Independent approval freezes each request revision, the exact job and catalog pins and its optional weights. A weight change requires a new reviewed request. An algorithm change needs a new policy identifier and invalidates current decisions without rewriting history.

1. A scoped published current technically validated revision and live linked professional qualification are prerequisites. Mandatory requirements and prohibited evidence take precedence. A failed gate has no score or rank.
2. Score each distinct competency revision once. Prefer exact evidence, then an approved single directed edge with sufficient source and target levels. Never compose or reverse edges. Duplicate proof adds no credit. Ambiguous proof cannot pass.
3. Each optional criterion has integer weight 1–100, default 1. Let D be their sum and N the weight of verified optional passes. For D positive score = 100 N / D, including missing items in D. Display two decimals rounded half up. Rank on N before rounding because D is constant per request. With D zero show no numerical score and equal rank for eligible candidates.
4. Dense rank ties share a rank, then sort by employee ID only for presentation. The requested count caps the shortlist, not discovery. Humans resolve ties. Evidence completeness reports observed items out of all requirements, independently of the score. Insufficient observed levels are evidence, not passes.
5. No cost, inferred performance, hiring probability, model ranking or availability bonus. Unknown availability remains unknown. No score grants employment or execution.

With mandatory A and optional B and C weighted 3 and 1, A+B yields 75.00. B+C without A is unranked. A alone earns 0.00 when both optional items exist.
