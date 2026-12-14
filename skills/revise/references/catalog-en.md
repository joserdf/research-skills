# Catalog of problems, English

Each entry names a pattern, says how to spot it and what to do instead. The
patterns are signs of text that was generated or padded rather than written
for a reader. One instance proves nothing: list a pattern when it recurs, or
when one instance costs the reader something.

Adapted from `humanizer` by blader and `academic-humanizer` by AIScientists-Dev,
both MIT licensed; see `../NOTICE`.

## A. Clarity

These come first: they cost the reader most, whoever wrote the text.

- **A1. Buried point.** The sentence that says what was found sits at the end
  of a paragraph or under setup. Put the claim first, then its support.
- **A2. Overlong sentence.** More than about 35 words, or two claims joined by
  "and" or "which". Split it at the claim boundary.
- **A3. Undefined term or symbol.** A term, abbreviation or symbol used before
  it is defined, or defined far from its first use.
- **A4. Term drift.** One thing named in two ways ("accuracy", "score",
  "performance"). Pick one name and keep it.
- **A5. Vague quantity.** "Many", "a large number", "significantly" (without a
  test) where the text has the number. Give the number.
- **A6. Missing referent.** "This", "it" or "these" whose referent is not the
  last thing named. Name the referent.
- **A7. Hidden actor.** A passive sentence where the reader needs to know who
  or what did it. Passive voice that names a method or follows the field's
  convention is fine.

## B. Staging

- **B1. "Not X, but Y".** A contrast with a position nobody holds ("this is
  not just a tool, but a framework"). State Y.
- **B2. One-line closer.** A short sentence at the end of a paragraph that
  repeats the paragraph as a slogan. Delete it.
- **B3. Deep-sounding saying.** A general truth that adds nothing ("data is
  only as good as its labels"). Delete it or replace it with the specific fact.
- **B4. Staged run-up.** "Here is the thing:", "The answer? ...", "What does
  this mean? It means ...". Say it directly.
- **B5. Arguing with no one.** Rebutting an objection nobody raised. Keep a
  rebuttal only when a reader or the literature raises it, and cite it.

## C. Rhythm

- **C1. Forced triads.** Lists of exactly three adjectives or nouns, again and
  again ("robust, scalable and efficient"). Keep the items that are true and
  backed by a result.
- **C2. Repeated openings.** Consecutive sentences or paragraphs starting the
  same way ("Moreover", "Additionally", "Furthermore"). Most connectives can go.
- **C3. Dashes everywhere.** Em dashes used for asides in most paragraphs. Use
  commas, parentheses or two sentences.
- **C4. Stacked qualifiers.** "Very significantly", "highly robust", "truly
  novel". Drop the intensifier.
- **C5. Hyphenated pairs.** "Data-driven, user-centric, end-to-end" strings.
  Say what the method does.

## D. Inflation

- **D1. Inflated words.** "Delve", "leverage", "utilize", "pivotal",
  "crucial", "landscape", "realm", "tapestry", "intricate", "underscore",
  "showcase", "foster", "seamless", "groundbreaking", "paramount". Use the
  plain word ("use", "show", "important") or none.
- **D2. Inflated significance.** "Plays a crucial role", "marks a significant
  step", "opens new avenues". State what the result changes, with its number.
- **D3. Novelty padding.** "To the best of our knowledge, this is the first",
  "a novel approach". Keep "first" only when the literature search supports it,
  and say which search.
- **D4. Contribution clichés.** "Paves the way", "sheds light on", "bridges the
  gap". Say what was shown.
- **D5. Vague association.** "X is closely linked to Y", "has implications
  for Z" without the link. Give the relation or delete it.
- **D6. Dangling "-ing" phrase.** "..., highlighting the importance of ...",
  "..., demonstrating ...". Make it a sentence with a subject, or delete it.
- **D7. Borrowed authority.** "Experts agree", "studies show", "it is well
  known" without a citation. Cite, or drop the claim.
- **D8. Over-claiming verbs.** "Proves", "demonstrates", "establishes",
  "confirms" for a result that "shows", "suggests" or "is consistent with".
  Match the verb to the evidence: one run on one data set does not prove.
- **D9. Avoiding "is" and "has".** "Serves as", "stands as", "boasts",
  "features". Use "is" and "has".

## E. Formatting

- **E1. Bold for emphasis** in running text. Remove it; the sentence should
  carry the weight.
- **E2. Decorative headings** on short passages, or a heading that repeats the
  first sentence below it.
- **E3. Bullet lists for an argument.** Reasoning chopped into bullets loses
  its connectives. Write a paragraph; keep lists for parallel items.
- **E4. Curly and straight quotes mixed**, or typographic marks LaTeX would
  produce on its own. Follow the document's convention.

## F. Leftovers

- **F1. Chatbot residue.** "Certainly!", "I hope this helps", "Let me know",
  "Great question", "As an AI". Delete.
- **F2. Knowledge-limit disclaimers.** "As of my last update". Delete, and
  check the fact it hedges.
- **F3. Writing about the document.** "In this section, we will discuss ...",
  "It is worth noting that", "It is important to mention". Say the thing.
- **F4. Re-explaining.** The same point said again in other words in the next
  sentence or paragraph. Keep the better one.
- **F5. Summary of what was just said** at the end of a short section. Delete.

## G. Academic

- **G1. Hedging by vagueness.** "Results may vary in some cases". A hedge
  should name the condition and tie to the evidence ("on data sets with fewer
  than 100 samples, accuracy fell to 0.7").
- **G2. Citation dumping.** Five references after a general sentence. Keep the
  ones that support that sentence, and say what each one shows when it matters.
- **G3. Formulaic opener.** "In recent years, X has attracted considerable
  attention". Start with the problem.
- **G4. Claim without evidence.** A sentence that states a result with no
  number, figure, table or citation behind it. Point to the evidence, or mark
  it as a question for the author.
- **G5. Boilerplate emphasis.** "It should be emphasized that", "Notably",
  "Importantly". Delete; if it matters, the content shows it.

## What to keep

The fidelity rules in `../SKILL.md` come first. In addition, do not "fix":

- hedges tied to evidence ("suggests", "is consistent with" after one run);
- passive voice where the method, not the actor, is the subject;
- "we" where the venue or the author uses it;
- technical terms, even repeated ones, and the field's established phrases;
- the author's own voice and choices that the voice profile records.
