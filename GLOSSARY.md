# AI Career Mentor

The language of a coaching product in which people practise job interviews and receive AI-assisted feedback on their answers.

## Language

### Accounts

**Account**:
The login that owns a **Candidate**'s **Interviews**, identified by an email address.
_Avoid_: User, profile

**Unconfirmed Account**:
An **Account** whose email address has not been proved to belong to the person who signed up. It cannot be used to log in.

### Interviews

**Candidate**:
A person practising for a job through the product.
_Avoid_: Applicant, interviewee

**Interview**:
One practice session in which a **Candidate** answers a set of **Questions** for a target role. It can be left unfinished and resumed.
_Avoid_: Test, exam, quiz

**Question**:
A single prompt put to the **Candidate** within an **Interview**.

**Answer**:
What the **Candidate** submitted for a **Question**. It is final once submitted; trying again means a new **Interview**.
_Avoid_: Response, attempt

**Skipped Question**:
A **Question** left unanswered when the **Candidate** chose to end the **Interview** early. It is reported but does not affect the **Overall Score**.
_Avoid_: Failed question, zero-score question

**Completed Interview**:
An **Interview** in which every **Question** has either an **Evaluation** or was skipped, with at least one **Evaluation**. Only a completed interview has an **Overall Score**.

**Cancelled Interview**:
An **Interview** ended or discarded without counting. It has no **Overall Score**.
_Avoid_: Failed interview, abandoned interview

**Level**:
How experienced the **Candidate** is: Beginner, Intermediate or Advanced. It describes the person, never the **Interview**.
_Avoid_: Seniority, difficulty

**Difficulty**:
How demanding the **Interview** is: Basic, Medium or Hard. It is suggested by the **Candidate**'s **Level**, but the **Candidate** may choose another.
_Avoid_: Level

### Assessment

**Evaluation**:
The AI-assisted assessment of one **Answer**: its **Category Scores** and written feedback. It is a practice aid, not a measurement of ability.
_Avoid_: Grade, result

**Pending Evaluation**:
The state of an **Answer** that is saved but not yet assessed, usually because the assessment failed and can be retried.

**Evaluator Certainty**:
How sure the evaluator is of its own **Evaluation**: low, medium or high. It never affects a score.
_Avoid_: Confidence (reads as the **Candidate**'s confidence)

**Rubric**:
A fixed, versioned set of scoring categories and their weights. Scores are only comparable under the same **Rubric** version.

**Category Score**:
The 0–10 score an **Evaluation** gives an **Answer** in one **Rubric** category.

**Overall Score**:
The 0–10 figure derived from **Category Scores** using the **Rubric**'s weights. An unfinished **Interview** has no **Overall Score**, which is different from scoring zero.

**Legacy Score**:
A score given before the first **Rubric** version. It is shown in history but never compared with an **Overall Score**.

**Delivery Metric**:
An observable property of how an **Answer** was spoken, such as pace, pauses or filler words. It says nothing about the **Candidate**'s emotions or personality.
_Avoid_: Emotion analysis, confidence score
