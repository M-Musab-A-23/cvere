import { useRef, useState, type FormEvent } from "react";
import { Button } from "../../../components/ui/Button";
import { Input } from "../../../components/ui/Input";
import { Select } from "../../../components/ui/Select";
import { Card } from "../candidate/Card";

export const ROLES: Array<{ value: string; label: string }> = [
  { value: "admin", label: "Admin" },
  { value: "recruiter", label: "Recruiter" },
  { value: "interviewer", label: "Interviewer" },
];

export type NewUser = { email: string; full_name: string; role: string };

const EMPTY: NewUser = { email: "", full_name: "", role: "recruiter" };

type Props = { busy: boolean; onCreate: (user: NewUser) => Promise<boolean> };

/** Adds an account. The server makes a one-time password, which the page shows once. */
export function CreateUserForm({ busy, onCreate }: Props) {
  const [form, setForm] = useState<NewUser>(EMPTY);
  const [errors, setErrors] = useState<Partial<Record<"full_name" | "email", string>>>({});
  const nameRef = useRef<HTMLInputElement>(null);
  const emailRef = useRef<HTMLInputElement>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const found: typeof errors = {};
    if (!form.full_name.trim()) found.full_name = "Enter the person's full name.";
    if (!form.email.trim()) found.email = "Enter an email address.";
    else if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(form.email.trim())) found.email = "Enter an email address like name@example.com.";
    setErrors(found);
    if (found.full_name) return nameRef.current?.focus();
    if (found.email) return emailRef.current?.focus();
    if (await onCreate({ ...form, full_name: form.full_name.trim(), email: form.email.trim() })) setForm(EMPTY);
  }

  return (
    <Card title="New user" subtitle="A one-time password is generated and shown once.">
      <form className="grid items-start gap-ds-sm md:grid-cols-[1fr_1fr_200px_auto]" onSubmit={submit} noValidate aria-label="New user">
        <Input
          ref={nameRef}
          label="Full name"
          required
          maxLength={200}
          value={form.full_name}
          onChange={(e) => setForm({ ...form, full_name: e.target.value })}
          error={errors.full_name}
        />
        <Input ref={emailRef} label="Email" type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} error={errors.email} />
        <Select label="Role" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} options={ROLES} />
        <Button type="submit" loading={busy} className="md:mt-[26px]">
          Create user
        </Button>
      </form>
    </Card>
  );
}
