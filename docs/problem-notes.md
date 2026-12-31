# Problem notes

Do students struggle to find research labs? Real answers only. This file will be
public, so leave out names and anything that identifies a person.

## Student answers

Ask each student:

1. How would you find a research lab at A&T?
2. What exactly would you type into a search? (Keep their exact words.)
3. Would you test an app for this later?

Collected by Brandon by message and added on 2026-12-31. The first line is shortened.
The search is in their own words.

### Student 1

- How they would find a lab: Ask professors in their department. Having one place to find labs that match their interests would make it easier.
- What they would type: “undergraduate research in cloud computing, cybersecurity, and artificial intelligence.”
- Would test later: yes

### Student 2

- How they would find a lab: Look on a website that lists current projects, then find the professor in person, talk about the research and bring a resume.
- What they would type: did not say
- Would test later: yes

### Student 3

- How they would find a lab: Ask a professor or look through A&T's website.
- What they would type: “ux design, human-computer interaction, or ai in product design”
- Would test later: yes

### Student 4

- How they would find a lab: Search on social media or LinkedIn.
- What they would type: “engineering, robotics, manufacturing, construction, building, hands-on, etc.”
- Would test later: yes

### Student 5

- How they would find a lab: Check email for research opportunities, then ask a professor.
- What they would type: “Ai research opportunities”
- Would test later: yes

### Student 6

- How they would find a lab: Not interested in research. Would ask professors or peers. Says most people rely on word of mouth, and that school emails are easy to scroll past and rarely mention pay.
- What they would type: does not know
- Would test later: yes

### Student 7

- How they would find a lab: Search through the emails their college sends about labs.
- What they would type: “something about oral microbiology or dental research”
- Would test later: did not say

### Student 8

- How they would find a lab: Email the head of the department and a professor.
- What they would type: “biology, patient care, and mentorship”
- Would test later: did not say

### Student 9

- How they would find a lab: Contact the professor closest to the topic, in person or by email.
- What they would type: “kinesiology, exercise science, cognitive functions, orthopedic injuries, physical rehabilitation/therapy”
- Would test later: yes

### Student 10

- How they would find a lab: did not say
- What they would type: “a type of programming or discipline like “ai” or “embedded systems” “c++” etc”
- Would test later: yes

### Student 11

- How they would find a lab: Scroll through the website.
- What they would type: “medical, sickle cell, engineering, biomechanics”
- Would test later: yes

### Student 12

- How they would find a lab: Ask friends who already do research, or look up professors in the department.
- What they would type: “AI, machine learning, neural networks, deep learning, natural language processing, etc”
- Would test later: yes

### Student 13

- How they would find a lab: Connect with faculty and upperclassmen, who know which labs will have openings.
- What they would type: “cybersecurity, machine learning, AI, and soft dev”
- Would test later: yes, later

### Searches for the test set

These go in `search/test_set.csv` once Brandon has written down who fits. The group
was drawn at random, by student, before anyone was labeled. Student 10 named three
separate searches. "embedded systems" and "c++" are rows in the same group. "ai" is
left out, because it means the same as student 5's search, which is in the final group.

| Student | Interest | Group |
|---|---|---|
| 1 | undergraduate research in cloud computing, cybersecurity, and artificial intelligence | practice |
| 3 | ux design, human-computer interaction, or ai in product design | final |
| 4 | engineering, robotics, manufacturing, construction, building, hands-on | final |
| 5 | Ai research opportunities | final |
| 7 | oral microbiology or dental research | practice |
| 8 | biology, patient care, and mentorship | practice |
| 9 | kinesiology, exercise science, cognitive functions, orthopedic injuries, physical rehabilitation/therapy | practice |
| 10 | embedded systems | practice |
| 10 | c++ | practice |
| 11 | medical, sickle cell, engineering, biomechanics | final |
| 12 | AI, machine learning, neural networks, deep learning, natural language processing | final |
| 13 | cybersecurity, machine learning, AI, and soft dev | practice |

**How they were labeled.** Brandon read a page of each professor's topics and newest
titles (`python -m labeling.summary`), before any search code existed. A narrow search
needs at least two titles that fit. A broad one needs at least half of the titles shown.

Claude checked some answers against those rules, and Brandon decided. This changed
these:

- Student 4: Yuan was removed.
- Student 10, "c++": Scavotto was removed.
- Student 12: Abdelsalam, Khorsandroo, Odeyomi, Roy and Yuan were added, and Xu was
  removed. Claude counted the titles, so this answer is less independent than the others.
- Student 5: the same list as student 12, which Claude suggested.
- Student 13: Zhang was added, to match student 12.
- Student 1: the same list as student 13, which Claude suggested.

## Professor's answer

- How students find them now:

## Name check

- Does anybody at A&T already use the name Aggie Atlas:

## A&T Scholars

Background from a web search, not a hands-on check:
[what A&T already has](EXISTING_TOOLS.md).

- Does well:
- Does badly:

## Department

- Chosen department: Computer Science, picked by Brandon on 2026-12-29.
- Background: [department comparison](DEPARTMENTS.md), which suggested it. The
  counts there are rough and not checked by hand.
- Brandon's own reason:

## What students struggle with

Fill this in after the answers above. If they do not struggle, change the plan
before Phase 2.
