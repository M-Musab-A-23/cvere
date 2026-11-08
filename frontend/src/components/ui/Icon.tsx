import {
  Activity,
  ArrowLeft,
  ArrowRight,
  Award,
  BookOpen,
  Briefcase,
  Calendar,
  ChartColumn,
  Check,
  CircleCheck,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clock,
  Code,
  Copy,
  Cpu,
  Download,
  Ellipsis,
  ExternalLink,
  Eye,
  EyeOff,
  FileText,
  Flag,
  Filter,
  GitBranch,
  Info,
  Layers,
  LayoutDashboard,
  Link,
  Lock,
  LogOut,
  Mail,
  MapPin,
  Menu,
  MessageSquare,
  Plus,
  RefreshCw,
  Scale,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  SquareKanban,
  TriangleAlert,
  Upload,
  User,
  Users,
  X,
  type LucideProps,
} from "lucide-react";
import type { ComponentType } from "react";

// Figma icon names mapped to lucide-react, so a design handoff can say "Icon/alert-triangle" and
// the code says <Icon name="alert-triangle" />.
const icons = {
  activity: Activity,
  "alert-triangle": TriangleAlert,
  "arrow-left": ArrowLeft,
  "arrow-right": ArrowRight,
  award: Award,
  "bar-chart": ChartColumn,
  board: SquareKanban,
  "book-open": BookOpen,
  briefcase: Briefcase,
  calendar: Calendar,
  check: Check,
  "check-circle": CircleCheck,
  "chevron-down": ChevronDown,
  "chevron-left": ChevronLeft,
  "chevron-right": ChevronRight,
  clock: Clock,
  code: Code,
  copy: Copy,
  cpu: Cpu,
  dashboard: LayoutDashboard,
  download: Download,
  "external-link": ExternalLink,
  eye: Eye,
  "eye-off": EyeOff,
  "file-text": FileText,
  filter: Filter,
  flag: Flag,
  "git-branch": GitBranch,
  info: Info,
  layers: Layers,
  link: Link,
  lock: Lock,
  "log-out": LogOut,
  mail: Mail,
  "map-pin": MapPin,
  menu: Menu,
  message: MessageSquare,
  more: Ellipsis,
  plus: Plus,
  refresh: RefreshCw,
  scale: Scale,
  search: Search,
  "shield-check": ShieldCheck,
  sliders: SlidersHorizontal,
  user: User,
  users: Users,
  upload: Upload,
  x: X,
} satisfies Record<string, ComponentType<LucideProps>>;

export type IconName = keyof typeof icons;
export const iconNames = Object.keys(icons) as IconName[];

/** The only sizes icons are drawn at. */
export type IconSize = 16 | 18 | 20 | 24;

/** One stroke width for every icon, so the set looks like one family. */
const STROKE = 1.75;

type Props = Omit<LucideProps, "ref" | "size" | "strokeWidth" | "absoluteStrokeWidth"> & {
  name: IconName;
  size?: IconSize;
};

/** The single way to draw an icon (lucide-react, named as in Figma). It is decorative by default
 *  and hidden from assistive technology; pass `aria-label` only when the icon stands alone, and
 *  prefer a labelled button around it. */
export function Icon({ name, size = 16, ...rest }: Props) {
  const Cmp = icons[name];
  const labelled = rest["aria-label"] !== undefined;
  return (
    <Cmp
      size={size}
      strokeWidth={STROKE}
      aria-hidden={labelled ? undefined : true}
      role={labelled ? "img" : undefined}
      focusable="false"
      {...rest}
    />
  );
}
