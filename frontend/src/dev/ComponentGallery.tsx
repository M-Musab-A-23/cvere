// Developer-only page (route /dev/components, not built into production). Every component in
// every variant, so each one can be checked against the Figma Components page.
import { useState, type ReactNode } from "react";
import {
  AppSidebar,
  AppTopBar,
  Avatar,
  Badge,
  BoardCard,
  Button,
  ButtonLink,
  Callout,
  CandidateRankRow,
  Checkbox,
  ClaimCard,
  CvUpload,
  DimensionScore,
  EmptyState,
  EvidenceItem,
  Icon,
  IconButton,
  Input,
  JobCard,
  Logo,
  Modal,
  NavGroup,
  NavItem,
  ReasonModal,
  Search,
  Segmented,
  Select,
  SiteNav,
  Skeleton,
  SkeletonLines,
  StatCard,
  Table,
  TableBody,
  TableCell,
  TableHeadCell,
  TableHeader,
  TableRow,
  TabPanel,
  Tabs,
  Textarea,
  TextLink,
  Toast,
  ToastProvider,
  Toggle,
  VerdictBadge,
  iconNames,
  useToast,
  type BadgeTone,
  type Verdict,
} from "../components/ui";

function Section({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-ds-md">
      <div>
        <h2 className="text-h3">{title}</h2>
        {note && <p className="text-mono-s text-ink-subtle">{note}</p>}
      </div>
      {children}
    </section>
  );
}

const Row = ({ children }: { children: ReactNode }) => <div className="flex flex-wrap items-start gap-ds-lg">{children}</div>;
const Dark = ({ children, className = "" }: { children: ReactNode; className?: string }) => (
  <div className={`glass-panel flex flex-wrap items-start gap-ds-md p-ds-lg ${className}`}>{children}</div>
);
const Card = ({ children, className = "" }: { children: ReactNode; className?: string }) => (
  <div className={`glass-card flex flex-wrap items-start gap-ds-md p-ds-lg ${className}`}>{children}</div>
);

const tones: BadgeTone[] = ["success", "info", "neutral", "danger", "warning", "accent"];
const verdicts: Verdict[] = ["supported", "partly_supported", "unverifiable", "contradicted", "unchecked"];

function Controls() {
  const [seg, setSeg] = useState("6");
  const [on, setOn] = useState(true);
  const [file, setFile] = useState<File | null>(null);
  const [checked, setChecked] = useState(true);
  return (
    <div className="flex w-full max-w-[340px] flex-col gap-ds-md">
      <Input label="Email address" placeholder="name@example.com" helper="We send your status link here." />
      <Input label="Email address" defaultValue="ayesha@" error="Enter a valid email address." />
      <Input label="Decision" defaultValue="Locked after a decision" disabled helper="We send your status link here." />
      <Select
        label="Work type"
        options={[
          { value: "ft", label: "Full time" },
          { value: "pt", label: "Part time" },
        ]}
      />
      <Search aria-label="Search" shortcut="K" placeholder="Search candidates, jobs, claims…" />
      <Textarea label="Reason" placeholder="Reason (required when you disagree with the suggestion)" />
      <Checkbox checked={checked} onChange={(e) => setChecked(e.target.checked)} label="I agree to the processing described above" />
      <Checkbox defaultChecked={false} label="Not ticked" />
      <Checkbox label="With an error" error="You need to agree before you can apply." />
      <div className="flex gap-ds-md">
        <Toggle checked={on} onChange={setOn} label={on ? "On" : "Off"} />
        <Toggle checked={false} onChange={() => undefined} aria-label="Always off" />
      </div>
      <Segmented
        aria-label="Time range"
        value={seg}
        onChange={setSeg}
        options={[
          { value: "3", label: "3 months" },
          { value: "6", label: "6 months" },
          { value: "9", label: "9 months" },
        ]}
      />
      <CvUpload file={file} onChange={setFile} />
      <CvUpload file={new File(["x"], "ayesha-raza-cv.pdf", { type: "application/pdf" })} onChange={() => undefined} progress={64} />
    </div>
  );
}

function ToastDemo() {
  const { show } = useToast();
  return (
    <Button variant="secondary" onClick={() => show({ message: "Candidate #0142 shortlisted", actionLabel: "Undo" })}>
      Show a toast
    </Button>
  );
}

function ModalDemo() {
  const [plain, setPlain] = useState(false);
  const [reason, setReason] = useState(false);
  return (
    <>
      <Button variant="secondary" onClick={() => setPlain(true)}>
        Open Modal
      </Button>
      <Button variant="secondary" onClick={() => setReason(true)}>
        Open reason Modal
      </Button>
      <Modal open={plain} title="Plain modal" onClose={() => setPlain(false)}>
        <p className="text-body-s text-ink-secondary">Focus stays inside. Escape or the backdrop closes it.</p>
        <Button onClick={() => setPlain(false)}>Done</Button>
      </Modal>
      <ReasonModal
        open={reason}
        title="Reject a suggested candidate"
        warning={{ title: "This goes against the suggestion", body: "Write a reason of at least 10 characters. It is saved in the audit log." }}
        confirmLabel="Reject with reason"
        onCancel={() => setReason(false)}
        onConfirm={() => setReason(false)}
      />
    </>
  );
}

function TabsDemo() {
  const [tab, setTab] = useState("assessment");
  const tabs = [
    { id: "overview", label: "Overview" },
    { id: "assessment", label: "Assessment" },
    { id: "verification", label: "Verification" },
    { id: "interviews", label: "Interviews" },
    { id: "decision", label: "Decision" },
  ];
  return (
    <div className="flex flex-col gap-ds-sm">
      <Tabs aria-label="Candidate sections" idBase="demo" tabs={tabs} value={tab} onChange={setTab} />
      {tabs.map((t) => (
        <TabPanel key={t.id} idBase="demo" id={t.id} active={t.id === tab} className="text-body-s text-ink-secondary">
          Panel: {t.label}
        </TabPanel>
      ))}
    </div>
  );
}

const sections = [
  {
    title: "Workspace",
    items: [
      { to: "/dev/components", label: "Dashboard", icon: "dashboard" as const, end: true },
      { to: "/dev/jobs", label: "Jobs", icon: "briefcase" as const, count: 3 },
      { to: "/dev/activity", label: "Activity", icon: "activity" as const },
    ],
  },
  {
    title: "Hiring",
    items: [
      { to: "/dev/board", label: "Pipeline board", icon: "board" as const, count: 12 },
      { to: "/dev/interviews", label: "Interviews", icon: "calendar" as const, count: 4 },
    ],
  },
];

export default function ComponentGallery() {
  const [search, setSearch] = useState("");
  return (
    <ToastProvider>
      <div className="bg-page px-ds-md py-12 font-body sm:px-ds-lg">
        <div className="mx-auto flex max-w-6xl flex-col gap-12">
          <header>
            <p className="text-overline text-accent">Component library</p>
            <h1 className="text-h1">Components</h1>
          </header>

          <Section title="Logo" note="size sm / md / lg, on dark and on white, mark only">
            <Row>
              <Dark>
                <Logo size="sm" />
                <Logo />
                <Logo size="lg" />
                <Logo markOnly />
              </Dark>
              <div className="flex items-center rounded-card bg-white p-ds-lg">
                <Logo tone="on-white" />
              </div>
            </Row>
          </Section>

          <Section title="Buttons" note="Primary, Secondary, Ghost and Danger, each in M and L, icon button, text link, disabled, loading">
            <Row>
              <Dark className="flex-col">
                {(["primary", "secondary", "ghost", "danger"] as const).map((v) => (
                  <div key={v} className="flex flex-wrap items-center gap-ds-md">
                    <Button variant={v} size="M">Get started</Button>
                    <Button variant={v} size="L">Get started</Button>
                    <Button variant={v} disabled>Disabled</Button>
                  </div>
                ))}
                <div className="flex flex-wrap items-center gap-ds-md">
                  <Button loading>Saving</Button>
                  <Button icon="plus">New job</Button>
                  <ButtonLink to="/careers" variant="secondary">As a link</ButtonLink>
                  <IconButton icon="more" aria-label="More actions" />
                  <TextLink to="/careers">View evidence</TextLink>
                </div>
              </Dark>
              <Card className="flex-col">
                {(["primary", "secondary", "ghost", "danger"] as const).map((v) => (
                  <div key={v} className="flex flex-wrap items-center gap-ds-md">
                    <Button variant={v} size="M">Get started</Button>
                    <Button variant={v} size="L">Get started</Button>
                  </div>
                ))}
                <TextLink to="/careers">View evidence</TextLink>
              </Card>
            </Row>
          </Section>

          <Section title="Badges" note="6 tones, plus verdict mapping. Unverifiable is neutral, never red.">
            <Row>
              <Dark>
                {tones.map((t) => (
                  <Badge key={t} tone={t}>{t[0].toUpperCase() + t.slice(1)}</Badge>
                ))}
              </Dark>
              <Card>
                {tones.map((t) => (
                  <Badge key={t} tone={t}>{t[0].toUpperCase() + t.slice(1)}</Badge>
                ))}
                {verdicts.map((v) => (
                  <VerdictBadge key={v} verdict={v} />
                ))}
              </Card>
            </Row>
          </Section>

          <Section title="Inputs and controls" note="Input states, Select, Search, Textarea, Checkbox, Toggle, Segmented, CV upload">
            <Row>
              <Card>
                <Controls />
              </Card>
              <Dark>
                <Controls />
              </Dark>
            </Row>
          </Section>

          <Section title="Cards and data">
            <div className="grid grid-cols-1 gap-ds-lg md:grid-cols-2 lg:grid-cols-3">
              <StatCard value="24" label="Applications this week" helper="6 waiting for review" delta={{ text: "+12%" }} />
              <JobCard
                to="/careers/1"
                title="Junior Backend Engineer (Python/FastAPI)"
                summary="Build REST APIs in Python, model data in PostgreSQL and ship services in Docker."
                closing="Closes 30 Nov"
                team="Platform"
                workType="Full time"
              />
              <ClaimCard claimId="EXP-0" verdict="supported" claim="Built REST services in Python for 3 years at a fintech startup." />
              <ClaimCard claimId="PROJ-1" verdict="unverifiable" claim="Led a team of five on a payments migration." />
              <BoardCard candidate="CV-000142" suggested tier={{ label: "Strong match", tone: "accent" }} fit={74} coverage={100} notes={2} />
              <BoardCard candidate="CV-000143" fit={null} coverage={null} dragging />
            </div>
            <div className="grid grid-cols-1 gap-ds-md lg:grid-cols-2">
              <div className="flex flex-col gap-ds-sm">
                <DimensionScore dimension="Python proficiency" meta="Weight 22% · cites EXP-0, PROJ-1" level={4} />
                <DimensionScore dimension="Cloud deployment" meta="Weight 12% · no cited claims" level={null} />
                <DimensionScore dimension="Testing practice" meta="Weight 10%" level={1} />
              </div>
              <div className="flex flex-col gap-ds-sm">
                <CandidateRankRow rank="01" candidate="Candidate #0142" fit={82} low={74} high={90} tier={{ label: "Likely", tone: "success" }} />
                <CandidateRankRow rank="02" candidate="Candidate #0087" fit={68} low={55} high={80} tier={{ label: "Possible", tone: "info" }} note="tied 2–3" />
                <EvidenceItem source="github.com/aisha-r/booking-api" detail="Owner · 214 commits · checked 2 min ago" verdict="supported" />
                <EvidenceItem icon="award" source="credly.com/badges/9f3a" detail="No public page found to check against" verdict="unverifiable" />
              </div>
            </div>
          </Section>

          <Section title="Navigation" note="Nav item states, App sidebar, App top bar, Site nav, Tabs">
            <Row>
              <Dark className="w-[248px] flex-col">
                <NavGroup>
                  <NavItem to="/dev/a" label="Default" icon="dashboard" count={3} />
                  <NavItem to="/dev/b" label="Hover (move the pointer)" icon="briefcase" />
                  <NavItem to="/dev/c" label="Active" icon="board" count={3} active />
                </NavGroup>
              </Dark>
              <div className="h-[560px]">
                <AppSidebar sections={sections} user={{ name: "Sara Khan", role: "recruiter" }} onLogout={() => undefined} />
              </div>
            </Row>
            <div className="flex min-w-0 flex-col gap-ds-lg">
                <AppTopBar
                  search={{ value: search, onChange: setSearch }}
                  queue={{ label: "Model idle · 0 queued", state: "idle" }}
                  user={{ name: "Sara Khan", role: "recruiter" }}
                  onHelp={() => undefined}
                  onMessages={() => undefined}
                />
                <SiteNav
                  links={[
                    { to: "/", label: "Product" },
                    { to: "/#how-it-works", label: "How it works" },
                    { to: "/#fairness", label: "Fairness" },
                    { to: "/careers", label: "Careers" },
                  ]}
                  signIn={{ to: "/login" }}
                  cta={{ to: "/careers", label: "Book a demo" }}
                />
                <TabsDemo />
              </div>
          </Section>

          <Section title="Feedback and overlays" note="Callout tones, Toast, Empty state, Modal, reason Modal">
            <Row>
              <div className="flex w-[380px] max-w-full flex-col gap-ds-sm">
                <Callout tone="info" title="How scores work">Every level cites the claims behind it.</Callout>
                <Callout tone="warning" title="Must-have gap">No evidence found for Docker.</Callout>
                <Callout tone="fairness" title="Blind review">Identity stays hidden until you choose to show it.</Callout>
                <Callout tone="danger" title="Check failed">The GitHub check could not run.</Callout>
              </div>
              <div className="flex w-[380px] max-w-full flex-col gap-ds-md">
                <Toast message="Candidate #0142 shortlisted" actionLabel="Undo" />
                <EmptyState
                  title="No open jobs yet"
                  action={<Button>New job</Button>}
                >
                  Create a job, approve its rubric and publish it to start receiving applications.
                </EmptyState>
                <div className="flex flex-wrap gap-ds-sm">
                  <ToastDemo />
                  <ModalDemo />
                </div>
              </div>
            </Row>
          </Section>

          <Section title="Tables">
            <Table caption="Applications">
              <TableHeader>
                {["Candidate", "Stage", "Fit", "Coverage", "Flags", "Updated"].map((h) => (
                  <TableHeadCell key={h}>{h}</TableHeadCell>
                ))}
              </TableHeader>
              <TableBody>
                {[1, 2, 3].map((n) => (
                  <TableRow key={n} onActivate={() => undefined} rowLabel={`Open Candidate #014${n}`}>
                    <TableCell className="text-label-m text-ink">Candidate #014{n}</TableCell>
                    <TableCell><Badge tone="info">Screened</Badge></TableCell>
                    <TableCell className="text-label-m text-ink">74</TableCell>
                    <TableCell>100%</TableCell>
                    <TableCell><Badge tone="warning">Must-have gap</Badge></TableCell>
                    <TableCell className="text-ink-muted">2 h ago</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Section>

          <Section title="Loading and avatar">
            <Row>
              <Card className="w-[320px] flex-col"><SkeletonLines lines={3} /><Skeleton className="h-10 w-full" /></Card>
              <Dark><Avatar name="Sara Khan" /><Avatar name="Ali" size={32} /></Dark>
            </Row>
          </Section>

          <Section title="Icons" note={`${iconNames.length} icons, named as in Figma`}>
            <Dark>
              {iconNames.map((n) => (
                <div key={n} className="flex w-[104px] flex-col items-center gap-1 text-ink-secondary">
                  <Icon name={n} size={20} />
                  <span className="text-mono-s text-ink-subtle">{n}</span>
                </div>
              ))}
            </Dark>
          </Section>
        </div>
      </div>
    </ToastProvider>
  );
}
