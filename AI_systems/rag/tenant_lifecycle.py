import shutil

from rag.metadata_store import SQLiteMetadataStore
from rag.security import TenantNamespace


def delete_tenant_data(
    namespace: TenantNamespace,
    graph_store: object,
    confirm_tenant_id: str,
    job_store: SQLiteMetadataStore | None = None,
) -> None:
    if confirm_tenant_id != namespace.tenant_id:
        raise ValueError("Tenant deletion requires the exact tenant ID as confirmation")

    expected = TenantNamespace.create(namespace.tenant_id, namespace.data_dir.parent)
    if (
        namespace.key != expected.key
        or namespace.data_dir.resolve() != expected.data_dir.resolve()
        or namespace.data_dir.is_symlink()
        or namespace.vector_path.is_symlink()
    ):
        raise ValueError("Tenant namespace paths do not match the derived tenant directory")

    if getattr(graph_store, "workspace_id", None) != namespace.graph_workspace_id:
        raise ValueError("Graph store workspace does not match the tenant namespace")
    delete_workspace = getattr(graph_store, "delete_workspace", None)
    if not callable(delete_workspace):
        raise TypeError("Graph store does not support workspace deletion")

    delete_workspace()
    if job_store is not None:
        job_store.delete_ingestion_jobs_for_scope(namespace.key)
    if namespace.data_dir.exists():
        shutil.rmtree(namespace.data_dir)