import { Badge } from "@/components/ui/badge";
import { titleCase } from "@/lib/format";

const variants: Record<string, "default" | "success" | "warning" | "danger" | "info" | "accent"> = {
  ACTIVE: "success", PENDING: "warning", CONTACTED: "info", SCHEDULED: "accent", COMPLETED: "success", CANCELLED: "danger",
  DRAFT: "default", UNDER_OFFER: "warning", SOLD: "danger", RENTED: "danger", ARCHIVED: "default",
  REQUESTED: "warning", CONFIRMED: "success", SENT: "success", FAILED: "danger",
};

export function StatusBadge({ status }: { status: string }) {
  return <Badge variant={variants[status] ?? "default"}>{titleCase(status)}</Badge>;
}
