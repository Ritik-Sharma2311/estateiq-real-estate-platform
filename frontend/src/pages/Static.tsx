import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { Building2, Mail, MapPin, Phone } from "lucide-react";
import { useForm } from "react-hook-form";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input, Textarea } from "@/components/ui/input";
import { FieldError, Label } from "@/components/ui/label";
import { useDocumentTitle } from "@/hooks/queries";
import { api, errorMessage } from "@/lib/api";
import { contactSchema, type ContactValues } from "@/lib/schemas";

export function About() {
  useDocumentTitle("About");
  return (
    <div className="container max-w-3xl py-14">
      <h1 className="mb-4 text-4xl font-bold">About EstateIQ</h1>
      <p className="mb-6 text-lg text-muted-foreground">EstateIQ is a home-discovery platform for Delhi NCR that keeps the journey from first search to first viewing in one place.</p>
      <div className="space-y-6 leading-relaxed">
        <p>Search by locality, budget, property type and BHK, explore results on a map, shortlist favourites and compare them side by side. When something feels right, send an enquiry, request a viewing and follow every status change from your dashboard.</p>
        <p>Agents and administrators get their own console to publish listings, manage photos, move listings through their lifecycle and respond to enquiries.</p>
        <Card className="border-accent/40 bg-accent/10"><CardContent className="p-5 pt-5 text-sm"><b>Demonstration data.</b> Every listing, agent, price and photograph in this build is fictional sample data created to showcase the product. Nothing here represents a real property, a verified registration, or real market statistics.</CardContent></Card>
      </div>
      <div className="mt-8 flex gap-3"><Button asChild><Link to="/properties">Start exploring</Link></Button><Button variant="outline" asChild><Link to="/contact">Talk to us</Link></Button></div>
    </div>
  );
}

export function Contact() {
  useDocumentTitle("Contact");
  const form = useForm<ContactValues>({ resolver: zodResolver(contactSchema), defaultValues: { name: "", email: "", phone: "", message: "" } });
  const mutation = useMutation({
    mutationFn: (v: ContactValues) => api("/api/v1/enquiries/contact", { method: "POST", auth: false, body: { ...v, phone: v.phone || null } }),
    onSuccess: () => { toast.success("Message sent. We'll reply within one business day."); form.reset(); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const e = form.formState.errors;
  return (
    <div className="container grid gap-10 py-14 lg:grid-cols-[1fr_420px]">
      <div>
        <h1 className="mb-3 text-4xl font-bold">Contact us</h1>
        <p className="mb-8 text-muted-foreground">Questions about a listing, your account, or working with EstateIQ? Send us a note.</p>
        <form onSubmit={form.handleSubmit((v) => mutation.mutate(v))} className="space-y-4" noValidate>
          <div className="grid gap-4 sm:grid-cols-2">
            <div><Label htmlFor="c-name">Your name</Label><Input id="c-name" autoComplete="name" aria-invalid={!!e.name} {...form.register("name")} /><FieldError message={e.name?.message} /></div>
            <div><Label htmlFor="c-email">Email</Label><Input id="c-email" type="email" autoComplete="email" aria-invalid={!!e.email} {...form.register("email")} /><FieldError message={e.email?.message} /></div>
          </div>
          <div><Label htmlFor="c-phone">Phone (optional)</Label><Input id="c-phone" type="tel" aria-invalid={!!e.phone} {...form.register("phone")} /><FieldError message={e.phone?.message} /></div>
          <div><Label htmlFor="c-msg">Message</Label><Textarea id="c-msg" rows={6} aria-invalid={!!e.message} {...form.register("message")} /><FieldError message={e.message?.message} /></div>
          <Button type="submit" size="lg" disabled={mutation.isPending}>{mutation.isPending ? "Sending…" : "Send message"}</Button>
        </form>
      </div>
      <Card className="h-fit"><CardContent className="space-y-5 p-6 text-sm">
        <p className="font-serif text-lg font-semibold">EstateIQ demo desk</p>
        <p className="flex gap-3"><MapPin className="size-4 shrink-0 text-primary" /> Sample Residency Road, Dwarka, New Delhi (fictional address)</p>
        <p className="flex gap-3"><Phone className="size-4 shrink-0 text-primary" /> +91 00000 00000 (placeholder)</p>
        <p className="flex gap-3"><Mail className="size-4 shrink-0 text-primary" /> hello@estateiq.demo</p>
        <p className="flex gap-3"><Building2 className="size-4 shrink-0 text-primary" /> Mon–Sat, 9:00–18:00 IST</p>
      </CardContent></Card>
    </div>
  );
}

const FAQ: [string, string][] = [
  ["How do I search for a home?", "Use the search bar to describe what you want, for example “2 BHK for rent in Dwarka under 30k”, or open Buy / Rent and refine with filters for locality, budget, BHK, property type and furnishing. Your filters are saved in the page address so you can bookmark or share a search."],
  ["How do favourites and comparison work?", "Tap the heart on any listing to save it to your account. Use the compare button to add up to four homes, then open Compare to see price, area, price per sq ft and amenities side by side."],
  ["How do I contact an agent?", "Open a listing and use the enquiry form. Your enquiry appears under My enquiries where you can follow its status, see its history and request a viewing."],
  ["What do the enquiry statuses mean?", "Pending: sent and waiting. Contacted: the agent has replied. Scheduled: a viewing is confirmed. Completed: finished. Cancelled: closed by you or the agent."],
  ["Can I cancel an enquiry or viewing?", "Yes. Open My enquiries or Appointments and choose Cancel. Cancelling an enquiry lets you submit a new one for the same property."],
  ["Are these real listings?", "No. This build uses clearly marked fictional demonstration data only."],
  ["How do I change notification settings?", "Go to Dashboard → Notifications and switch email or in-app notifications on or off."],
];

export function Help() {
  useDocumentTitle("Help centre");
  return (
    <div className="container max-w-3xl py-14">
      <h1 className="mb-3 text-4xl font-bold">Help centre</h1>
      <p className="mb-8 text-muted-foreground">Quick answers to common questions.</p>
      <Accordion type="single" collapsible className="rounded-xl border bg-card px-5">
        {FAQ.map(([q, a], i) => (
          <AccordionItem key={q} value={`q${i}`}><AccordionTrigger>{q}</AccordionTrigger><AccordionContent>{a}</AccordionContent></AccordionItem>
        ))}
      </Accordion>
      <div className="mt-8 rounded-xl bg-secondary p-6 text-center"><p className="mb-3 font-medium">Still need help?</p><Button asChild><Link to="/contact">Contact support</Link></Button></div>
    </div>
  );
}

export function NotFound() {
  useDocumentTitle("Page not found");
  return (
    <div className="container flex flex-col items-center gap-4 py-24 text-center">
      <p className="font-serif text-7xl font-bold text-primary">404</p>
      <h1 className="text-2xl font-bold">We couldn&apos;t find that page</h1>
      <Button asChild><Link to="/">Back to home</Link></Button>
    </div>
  );
}
