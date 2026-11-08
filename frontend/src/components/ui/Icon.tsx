import {
  Activity,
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
  Cpu,
  Download,
  Ellipsis,
  ExternalLink,
  Eye,
  EyeOff,
  FileText,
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
  "arrow-right": ArrowRight,
  award: Award,
  "bar-chart": ChartColumn,
  board: SquareKanban,
  "book-open": BookOpen,
  briefcase: Briefcase,
  calendar: Calendar,
  check: Check,
  "circle-check": CircleCheck,
  "chevron-down": ChevronDown,
  "chevron-left": ChevronLeft,
  "chevron-right": ChevronRight,
  clock: Clock,
  code: Code,
  cpu: Cpu,
  dashboard: LayoutDashboard,
  download: Download,
  "external-link": ExternalLink,
  eye: Eye,
  "eye-off": EyeOff,
  "file-text": FileText,
  filter: Filter,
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

type Props = Omit<LucideProps, "ref"> & { name: IconName; size?: number };

/** Decorative by default (aria-hidden). Pass `aria-label` when the icon stands alone. */
export function Icon({ name, size = 16, strokeWidth = 1.75, ...rest }: Props) {
  const Cmp = icons[name];
  const labelled = rest["aria-label"] !== undefined;
  return (
    <Cmp
      size={size}
      strokeWidth={strokeWidth}
      aria-hidden={labelled ? undefined : true}
      role={labelled ? "img" : undefined}
      focusable="false"
      {...rest}
    />
  );
}
