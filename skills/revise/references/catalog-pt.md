# Catalog of problems, Portuguese

The entries of `catalog-en.md` (A to G) apply to Portuguese text too, with the
same letters and numbers. This file lists what changes in Portuguese: the words
and constructions that signal each pattern, and the problems that only
Portuguese has. Write the list of problems in the language of the conversation;
quote the text in Portuguese.

Adapted from `humanizer` by blader and `academic-humanizer` by AIScientists-Dev,
both MIT licensed; see `../NOTICE`.

## Portuguese signs of the shared patterns

- **B1. "Não X, mas Y".** "Não se trata apenas de uma ferramenta, mas de um
  arcabouço". State Y.
- **B4. Staged run-up.** "A questão é:", "E o resultado? ...", "Mas o que isso
  significa? Significa que ...".
- **C2. Repeated openings.** "Além disso", "Ademais", "Outrossim",
  "Adicionalmente", "Por outro lado", "Nesse sentido", "Dessa forma", "Vale
  ressaltar". Most can go.
- **C4. Stacked qualifiers.** "Extremamente relevante", "altamente
  significativo", "verdadeiramente inovador".
- **D1. Inflated words.** "Crucial", "fundamental", "primordial",
  "imprescindível", "robusto" (without a test), "potencializar", "alavancar",
  "otimizar" (when nothing is optimized), "cenário", "panorama", "âmbito",
  "notório", "ímpar", "inovador", "disruptivo", "mergulhar em". Use the plain
  word or none.
- **D2. Inflated significance.** "Desempenha um papel crucial", "representa
  um marco", "abre novos horizontes", "de suma importância".
- **D3. Novelty padding.** "Até onde sabemos, este é o primeiro trabalho",
  "uma abordagem inovadora".
- **D4. Contribution clichés.** "Preenche uma lacuna", "lança luz sobre",
  "abre caminho para", "contribui significativamente para o estado da arte".
- **D6. Dangling gerund.** "..., evidenciando a importância de ...",
  "..., demonstrando ...", "..., contribuindo para ...". Make it a sentence or
  delete it.
- **D7. Borrowed authority.** "Sabe-se que", "é amplamente aceito que",
  "estudos mostram" without a citation.
- **D8. Over-claiming verbs.** "Comprova", "demonstra", "evidencia",
  "garante" for a result that "mostra", "sugere" or "é compatível com".
- **D9. Avoiding "é" and "tem".** "Configura-se como", "constitui-se em",
  "apresenta-se como", "conta com". Use "é" and "tem".
- **F1. Chatbot residue.** "Claro!", "Com certeza!", "Espero ter ajudado",
  "Fico à disposição", "Ótima pergunta".
- **F3. Writing about the document.** "Nesta seção, será discutido ...",
  "Vale ressaltar que", "Cabe destacar que", "É importante mencionar que",
  "Convém salientar que".
- **G3. Formulaic opener.** "Nos últimos anos, X tem despertado crescente
  interesse", "Com o avanço da tecnologia", "Nos dias de hoje".
- **G5. Boilerplate emphasis.** "Destaca-se que", "Ressalta-se que",
  "Salienta-se que", "Observa-se que" (when nothing is being observed).

## Problems specific to Portuguese

- **P1. Nominalization.** "A realização da análise dos dados foi efetuada"
  instead of "os dados foram analisados" or "analisamos os dados". Turn the
  noun back into a verb.
- **P2. Empty verbs.** "Realizar", "efetuar", "proceder a", "promover",
  "possibilitar" around a noun that is the real action ("realizar a
  comparação" → "comparar").
- **P3. Gerund chains ("gerundismo").** "Vamos estar enviando", "estaremos
  analisando". Use the simple form.
- **P4. Anglicisms and calques.** "Performance" where "desempenho" fits,
  "endereçar um problema" for "tratar", "aplicar para" for "candidatar-se",
  "baseado em" repeated where "com base em" reads better. Keep established
  technical loanwords (software, cluster, pipeline) where the field uses them,
  in italics when the document's style asks for it.
- **P5. Excess "onde".** "Onde" for anything other than a place ("um modelo
  onde os pesos ..."). Use "em que" or "no qual".
- **P6. Ambiguous "o mesmo".** "O mesmo" as a pronoun ("o modelo foi treinado
  e o mesmo ..."). Use "ele", or repeat the noun.
- **P7. Indefinite-subject passive overload.** Paragraphs made only of
  "verificou-se", "observou-se", "constatou-se". Name what was measured, with
  its number.
- **P8. Decimal separator.** Mixed "0.93" and "0,93" in one document. Follow
  the document's convention; never change a number's value while doing so,
  and note it as a question when the convention is unclear.
- **P9. Crase and agreement.** Grammar slips ("à partir de", "devido à
  fatores"). List them; they are corrections, not style.

## What to keep

The fidelity rules in `../SKILL.md` and the list under "What to keep" in
`catalog-en.md` apply. In addition, keep the impersonal academic register
("analisaram-se", "os resultados indicam") where the venue or the author uses
it: P7 is about paragraphs that hide every measurement, not about each use of
"-se".
