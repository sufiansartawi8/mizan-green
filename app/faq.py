"""Public FAQ for banks and borrowers (/faq). Text approved by the founder on 23 Dec 2026.
Keep it to what the live demo does. No prices, funding, deal talks or open gaps: those stay internal."""

BANKS = [
    ("What does Verdit do?",
     "It checks a green loan request against the Jordan National Green Taxonomy (JNGT) before the credit decision. One check gives three answers: the green technical criteria, do no significant harm (DNSH) and minimum safeguards. The bank receives one report, and at each half-year end Verdit fills CBJ Template 3 from the loans the bank has signed off."),
    ("Does Verdit decide whether a loan is green?",
     "No. Verdit prepares the evidence and the classification; the bank verifies each document, decides and signs off. Verdit certifies no one."),
    ("How do you keep the rules accurate?",
     "Every rule carries the JNGT page it comes from and was checked against the official text by name and date. Where the JNGT sets no exact threshold, the rule is marked as Verdit's reading, separate from the JNGT text."),
    ("Is an Amber result counted as green?",
     "Never. Only Green counts in Template 3. Amber and loans still missing evidence are shown as such, in line with the JNGT FAQs."),
    ("What happens when the taxonomy or the CBJ template changes?",
     "Rules are kept as versioned data. An update is applied without a software release, and past loans can be re-checked under the new version, with the old result kept on record."),
    ("Where is our data kept?",
     "For a pilot, on a hosted cloud in a region the bank approves, under a data processing agreement. In production, Verdit can run inside the bank's own network."),
    ("Do we need to connect our core banking system?",
     "Not to start. A pilot runs on manual entry and file exports; an API and loan-system connection can follow in the bank's own IT schedule."),
    ("What is the savings guide?",
     "An estimate of what the financed project saves each year (energy, water, money) and how much of the monthly instalment it covers, shown as the borrower's figures. It is a guide for the bank, not a credit score, and it never changes the taxonomy result."),
    ("How is Verdit different from the EIB Green Checker?",
     "The EIB Green Checker is a free self-check against EU and EIB criteria. Verdit checks against the Jordan taxonomy, holds the evidence for the bank and fills the CBJ return. The two can be used side by side."),
]

BORROWERS = [
    ("Which loans can I check today?",
     "Rooftop solar for homes, businesses and factories, electric cars, and energy-saving equipment such as efficient motors and drives. More loan types will follow."),
    ("What do I need to provide?",
     "Pick what the loan is for and your supplier, upload the quotation (and, for solar, the grid approval), pin your site on the map and confirm one declaration. If your supplier is registered with Verdit, its product documents are added for you."),
    ("Do I need an account?",
     "No. You get a reference number and track your request with it and a one-time code."),
    ("What does my result mean?",
     "Green means the project meets the taxonomy; Amber or \"needs evidence\" means something is still missing or the project falls short; Not green means it does not qualify. Your bank confirms the result."),
    ("Who decides on my loan?",
     "Your bank. Verdit prepares the green check; the bank verifies your documents and makes the credit decision."),
    ("Does it cost me anything?",
     "No. The service is paid for by the bank."),
]

PAGE = ["Questions and answers", "For banks", "For borrowers",
        "Short answers on what Verdit does, what it does not do, and who decides.",
        "See how it works", "Start a project"]


def all_strings():
    out = list(PAGE)
    for q, a in BANKS + BORROWERS:
        out += [q, a]
    return out
