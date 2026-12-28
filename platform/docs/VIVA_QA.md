# Viva questions and answers

Answers are written to be defensible, which sometimes means conceding the
question.

## On the system

**Q. Your decision support system doesn't support any decisions. What have you built?**
It supports four: whether a batch's data is admissible at a given moment, what
the data quality actually is, what resistance phenotypes a set of isolates
carries, and whether a comparison between two models can be decided at the
available sample size. What it does not do is produce a vibriosis probability,
because no dataset exists that would let one be trained honestly. A system that
produced one anyway would be worse than this one, not better.

**Q. Isn't "it abstains" just a way of saying it doesn't work?**
No, and the distinction is testable. A broken system fails unpredictably and
gives no account of itself. This one refuses predictably, names the gate, names
the condition that would reopen it, and writes the refusal to an append-only
log. Gate A has six conditions and reports which is first unmet.

**Q. Why not train a model on what you have and label it experimental?**
Because the six-tank data has no onset times, so there is no outcome to fit, and
because a label does not survive contact with a user. The number would be
quoted; the label would not be.

**Q. What would make you turn it on?**
The four items in the dependency list: availability timestamps, onset times, 114
to 175 confirmed episodes, and five or more hatcheries. Gate A then opens one
condition at a time, each with its evidence.

## On the audit

**Q. You criticise the original work. Did you reproduce it first?**
Yes, before any criticism. All 101 files were verified byte-identical to the
archive as received, and remain so. The benchmark reproduced exactly — 45
eligible windows, 39 paired, 8.905 and 9.936 percentage points. The simulation
is bit-exact at seed 217 to six decimal places on all four AUC values. Nine
derived tables rebuild content-identically.

**Q. Your corrected benchmark favours a model the original didn't include. Isn't that unfair?**
It would be unfair to compare against a baseline chosen after seeing the
results. The drift baseline was specified before the comparison was run, along
with the other two changes, and all three were reported whether or not they
favoured the original. Two of them do not: adding the regime covariate improves
the original's own ridge model.

**Q. The cluster bootstrap says drift beats persistence; the sign test says nothing does. Which is it?**
Neither, and we report both. The cluster interval excludes zero because drift's
advantage in the untreated tanks is large; the sign test is at 1.000 because the
direction is split three and three. When two criteria disagree at n = 6, the
honest conclusion is that six tanks cannot settle it.

**Q. Isn't p = 1.000 on the 64-tank table just a small sample?**
It is worse than small. All six screen-negative tanks fall below 60% survival
and none above, so specificity is not estimable at any sample size with that
design. Power reaches only 0.74 against a true 50 percentage-point gap.

## On the research

**Q. What is novel here?**
Nothing methodological, and we say so in the manuscript. The literature review
found all three directions — eligibility contracts, calibrated abstention, joint
infection-and-resistance modelling — established elsewhere. The nearest
field-validated comparator is a cryptocaryoniasis random forest on 429 events.
What we claim is an audit that reproduces before it criticises and a protocol
specific enough to be falsified.

**Q. Two of your extracted values don't match the publication. Doesn't that invalidate the extraction?**
It makes it provisional in those two respects, which is why both are displayed
in the system beside the figures they affect. Seven of nine values reproduce,
including two exactly. We could have made flumequine agree by treating
intermediates as resistant; that is precisely why we did not, because an
extraction tuned until it matches its own check is no longer a check.

**Q. Your OOD experiment is synthetic. What does it prove?**
That three ordinary instrumentation failures sit near chance for four standard
detectors, and that the best detector fires on 30% of benign seasonal variation
against a nominal 5%. Both are properties of the detectors, demonstrated under
controlled conditions. Neither transfers a magnitude to the field, and the paper
says so.

**Q. All 34 isolates are MDR under both rules. So the convention doesn't matter?**
For this collection the classification does not change; the severity profile
changes a great deal — a modal 5 classes against a modal 7, with 8 isolates at 8
or 9 classes under the inclusive rule and none above 7 under the strict one. A
series that switched conventions between years would show a trend that is an
artefact of the definition.

## On the engineering

**Q. How do you know the implementation does what the paper says?**
170 tests, of which 10 run against PostgreSQL 16.16 rather than SQLite, plus a
72-check end-to-end journey against a running server. The journey found seven
real defects on its first run, each now fixed with a regression test.

**Q. Name the worst defect you found in your own code.**
A rejected CSV row called `session.rollback()`, which discarded every row
accepted before it in the same file. The job reported two rows accepted while
zero were stored. Per-row savepoints fix it and a regression test asserts the
reported count equals the stored count.

**Q. You said the eligibility engine was standard-library-only. Is it?**
No, and that was corrected. It depends on the standard library and on the schema
package, which uses Pydantic. What it does avoid, and what a test enforces, is
the scientific stack and anything from the model engine. A further test pins the
third-party surface to five packages.

**Q. Is it production ready?**
No, and no such claim is made. There has been no security assessment, no
penetration test, no certification and no load testing. The hardening in place
is a set of controls, not an assurance, and the rate limiter is per process.

## The hardest question

**Q. After all this work, you cannot predict vibriosis. Was the project a failure?**
The project set out to determine whether vibriosis can be predicted from the
available data. It determined that it cannot, and established precisely what
would be needed before it could — four specific recording requirements, none of
which can be satisfied retrospectively. That is an answer, not a failure. The
failure available here was to produce a model that looked like it worked, and
the eligibility contract exists because that failure is easy and quiet.
