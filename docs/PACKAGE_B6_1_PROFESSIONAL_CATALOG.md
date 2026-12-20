# B6.1 — Professional catalog

The library is an authorized projection of B3 JobFamily, ProfessionalJob and JobRevision. A family provides the category and bilingual labels. A revision provides the English and Arabic job title, seniority level, responsibilities, stated qualifications and required skills. Prerequisites are requirements rather than assertions about a person. A free-text qualification cannot satisfy a future certificate gate.

A talent_editor may attach one bilingual description to an exact job revision. Correction requires a new B3 revision with a fresh description. No legacy snapshot or digest changes. The library reads 25 revisions at a time by stable ID, including historical versions. The archived flag denotes the job lifecycle. No synthetic jobs are seeded by the migration.

For each requirement the service asks Catalog.mapping for Job, exact revision, step zero and original item. The resulting approved competency supplies bilingual names and mandatory status. The reviewed link supplies the proficiency level. Missing, ambiguous and expired links cannot produce a recognized requirement. An optional competency never supplies a required one. Specialties in the employee directory use independent certified programs, not a second profession taxonomy.

B6.2 must separately decide the structured certificate requirements of a recruitment request, freeze mandatory and optional criteria, and recheck validity. No ranking, recommendations, recruitment or admission are implemented here.
