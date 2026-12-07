# Data sources and licenses

| File | What it is | Origin | License |
|---|---|---|---|
| `rfp_1.txt`, `rfp_2.txt` | Fictional sample RFPs | Written for this project | Ours |
| `rfp_real_challengegov.txt` | **Real** Request for Quotation for the Challenge.gov platform (GSA, solicitation 47TCA0-18-Q-0001, 2018) | https://github.com/18F/tts-buy-challengegov-ideation/blob/master/solicitation_documents/RFQ.md | Public domain (US government work) and CC0 1.0, see `LICENSE_rfp_real_challengegov.txt` |
| `past_projects.json` | **Sample** projects, not real | Written for this project | Ours. Replace with real history when you can |
| `engineers.json` | **Sample** engineers, not real | Written for this project | Ours |
| `config.json` | Pricing assumptions | Ours. Exchange-rate and ITIDA values must be re-checked | Ours |

## More real RFPs you can download yourself (check each repository's license first)

- GSA SmartPay Agile Development RFQ (2023): https://github.com/GSA/SmartPay-RFQ/blob/main/RFQ.md
  (the repository has no license file; it is a US government work, so confirm before redistributing)
- Data.gov technical support RFQ: https://github.com/18F/tts-buy-datagov-technical-support-services
- Head Start TTA RFQ: https://github.com/18f/head_start_tta_rfq
- e-QIP prototype task order (CC0 stated in the repository): https://www.github.com/18F/bpa-opm-eqip

## Real software effort data (for reference, not used in the code)

Public research datasets such as Desharnais (77 projects, effort in person-hours), China (499 projects)
and Maxwell (62 projects) exist, but they contain effort and size numbers only. They have no project
descriptions, no estimated hours and no prices, so they cannot replace `past_projects.json`.
