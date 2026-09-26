import { ProjectWorkspace } from "@/components/ProjectWorkspace";

export default function ProjectPage({ params }: { params: { id: string } }) {
  return <ProjectWorkspace projectId={params.id} />;
}
