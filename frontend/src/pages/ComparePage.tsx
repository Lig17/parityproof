const WORK: [string, string, string, string][] = [
  ['ChartVoice', 'https://devpost.com/software/chartvoice', 'Reads a chart aloud in plain words, with a data table and checked numbers, for blind, low-vision and all readers.', 'It produces a spoken description. ParityProof tests whether a description settles chosen questions. Only a short public summary of ChartVoice was available to us.'],
  ['ChartCheck', 'https://aclanthology.org/2024.findings-acl.828/', 'Checks whether claims about a chart image are true, with explanations.', 'ParityProof also asks whether true claims are enough.'],
  ['VisText', 'https://vis.csail.mit.edu/pubs/vistext/', 'Provides over 12,000 charts with captions, for caption generation.', 'We use its captions as test material. It does not test whether a caption is sufficient.'],
  ['Chart4Blind', 'https://arxiv.org/abs/2403.06693', 'Converts chart images to accessible formats with human help.', 'It creates content. ParityProof checks content.'],
  ['MAIDR and Olli', 'https://arxiv.org/abs/2403.00717', 'Let blind and low-vision people explore charts through structured text. MAIDR adds sound and braille.', 'They are ways to read a chart. ParityProof checks whether static text is enough.'],
  ['Highcharts accessibility module', 'https://www.highcharts.com/docs/accessibility/accessibility-module', 'Adds text descriptions, screen-reader roles and keyboard access to published charts.', 'It delivers the text. ParityProof tests whether the text settles a question.'],
  ['VizAbility', 'https://arxiv.org/abs/2310.09611', 'Lets readers explore a chart by keyboard and by asking questions.', 'It helps readers directly. ParityProof helps authors before publishing.'],
  ['EmphasisChecker', 'https://arxiv.org/abs/2307.13858', 'Shows where a caption and a chart emphasise different things.', 'It compares emphasis. ParityProof compares answers.'],
  ['Query determinacy', 'https://dl.acm.org/doi/10.1145/1806907.1806913', 'Studies when a set of database views fixes the answer to a query.', 'The closest theory. ParityProof applies a bounded form of it, with text as the view.'],
]

export function ComparePage() {
  return (
    <div className="space-y-8">
      <header className="max-w-3xl"><h1 tabIndex={-1}>Why this is different</h1>
        <p className="mt-1 text-muted">AI can describe a chart. ParityProof verifies whether that description gives everyone access to the same information. When it does not, you get the proof: a second chart that fits the same words but has a different answer.</p></header>
      <section className="max-w-3xl"><h2>What you get that a score cannot give you</h2>
        <ul className="mt-1 list-disc space-y-1.5 pl-5">
          <li><strong className="font-semibold">Evidence you can check by hand.</strong> An “ambiguous” verdict always comes with a specific chart that fits the text and changes the answer.</li>
          <li><strong className="font-semibold">A question, not a grade.</strong> Text can be enough for “which is highest” and not for “by how much”.</li>
          <li><strong className="font-semibold">Refusal when unsure.</strong> Text that is not understood blocks the verdict. It is never skipped silently.</li>
        </ul></section>
      <section className="panel overflow-x-auto"><table className="data">
        <caption>Related work</caption>
        <thead><tr><th scope="col">Work</th><th scope="col">What it does</th><th scope="col">How this project differs</th></tr></thead>
        <tbody>{WORK.map(([name, url, does, differs]) => <tr key={name}><th scope="row"><a className="link" href={url}>{name}</a></th><td className="!text-left">{does}</td><td className="!text-left">{differs}</td></tr>)}</tbody>
      </table></section>
      <section className="max-w-3xl"><h2>Where others are ahead</h2>
        <ul className="mt-1 list-disc space-y-1.5 pl-5">
          <li>ChartVoice, Chart4Blind and VizAbility give readers something to use. ParityProof does not.</li>
          <li>MAIDR, VizAbility and Chart4Blind report studies with people. ParityProof has had none.</li>
          <li>The offline reader understands few freely written sentences. The benchmark page shows how few.</li>
        </ul></section>
      <section className="max-w-3xl"><h2>What is not new</h2><p>Constraint solving, minimal counterexamples and determinacy are established ideas. The contribution is applying them to accessible chart text. We have not done a systematic review and do not claim to be first.</p></section>
    </div>
  )
}
