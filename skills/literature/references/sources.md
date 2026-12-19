# Where to search

Use the databases that cover the field of the question, at least two. Prefer a
tool the agent has for a database (an MCP server for OpenAlex, PubMed, arXiv
or a similar index) over its web page. Without one, the public APIs below need
no key. Write each query in the Queries table as the database received it.

| Database | Covers | Query |
|---|---|---|
| OpenAlex | every field, 250M works, DOIs | `https://api.openalex.org/works?search=<terms>&filter=publication_year:>2015&per-page=100` |
| PubMed | biomedicine and life sciences | `https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term=<terms>&retmax=100` |
| arXiv | physics, mathematics, computer science, quantitative biology | `http://export.arxiv.org/api/query?search_query=all:<terms>&max_results=100` |
| Crossref | DOIs and metadata of journal papers | `https://api.crossref.org/works?query=<terms>&rows=100` |
| Semantic Scholar | every field, citations | `https://api.semanticscholar.org/graph/v1/paper/search?query=<terms>&limit=100` |

- Build the query from the question's concepts, with the synonyms of each one
  joined by OR and the concepts joined by AND, in the database's syntax.
- Take as many records as the user agreed; when the database reports more, say
  so in `reported` and take the first by its own relevance order.
- Follow the references of the most relevant included papers, and the papers
  that cite them, as a query of the database `other` (for example "references
  of 2024-silva-docking").
- Record the date each query ran: databases change, and the counts with them.
