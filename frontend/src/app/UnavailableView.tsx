export function UnavailableView({ title, text }: { title: string; text: string }) {
  return <header className="section-title">
    <div><h1>{title}</h1><p>{text}</p></div>
  </header>;
}
