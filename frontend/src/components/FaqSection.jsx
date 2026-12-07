const questions = [
  {
    question: "What is JobsDeck?",
    answer:
      "JobsDeck helps you search configured public job sources, compare listings with your resume, prepare application content, and track application activity.",
  },
  {
    question: "How does resume matching work?",
    answer:
      "JobsDeck compares extracted resume text with job descriptions and returns a match score and related content. The score is an estimate, not a hiring prediction.",
  },
  {
    question: "Which job sources are supported?",
    answer:
      "Configured feeds and public boards include Remotive, RemoteOK, We Work Remotely, Himalayas, Arbeitnow, Hacker News, Greenhouse, Lever, and Ashby. Other integrations can be enabled in the backend configuration.",
  },
  {
    question: "Can I upload my existing resume?",
    answer:
      "Yes. Upload a PDF resume from the Resume Upload page. JobsDeck extracts readable text and shows a preview.",
  },
  {
    question: "Does JobsDeck automatically submit applications?",
    answer:
      "Live submission is limited to the existing Internshala flow and requires live mode and account credentials. Other listings can be tracked, but the app does not submit them.",
  },
  {
    question: "Can I track application statuses?",
    answer:
      "Yes. The Applications page lists tracked applications and their current status, including pending, applied, or failed.",
  },
  {
    question: "How is resume information processed?",
    answer:
      "The backend extracts readable text from the uploaded PDF and stores the parsed resume with your account. When an OpenAI key is configured, the app may send resume and job text to OpenAI to generate tailored content; otherwise it uses a local heuristic fallback.",
  },
  {
    question: "Can I change my job preferences?",
    answer:
      "Yes. Update your role, location, experience level, and job type in the dashboard when searching for jobs.",
  },
  {
    question: "What if a job source is unavailable?",
    answer:
      "JobsDeck records a source warning and continues with results from other available sources.",
  },
];

export default function FaqSection() {
  return (
    <section id="faq" className="section-wrap py-24 sm:py-28">
      <div className="grid gap-10 lg:grid-cols-[0.7fr_1.3fr] lg:gap-20">
        <div>
          <p className="section-kicker">Questions</p>
          <h2 className="section-title">Clear answers about the workflow.</h2>
        </div>
        <div className="divide-y divide-white/10 border-y border-white/10">
          {questions.map(({ question, answer }) => (
            <details key={question} className="faq-item group py-5">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-6 text-left text-base font-medium text-white marker:hidden">
                {question}
                <span className="faq-toggle" aria-hidden="true" />
              </summary>
              <p className="max-w-2xl pt-4 text-sm leading-7 text-muted">{answer}</p>
            </details>
          ))}
        </div>
      </div>
    </section>
  );
}
