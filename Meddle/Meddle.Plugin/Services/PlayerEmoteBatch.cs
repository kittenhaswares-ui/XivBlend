using Meddle.Plugin.Models;

namespace Meddle.Plugin.Services;

internal static class PlayerEmoteBatch
{
    internal static string? ResolveKind(byte loadType, string key) => loadType switch
    {
        2 when key.StartsWith("emote/", StringComparison.Ordinal)
            || key.StartsWith("emote_sp/", StringComparison.Ordinal) => "Body",
        0 when key.StartsWith("facial/pose/", StringComparison.Ordinal) => "Face",
        _ => null,
    };

    internal static async Task<(int Cached, int Exported, int Failed)> RunAsync(
        AnimationCatalog catalog,
        Func<AnimationCatalogEntry, AnimationCatalogVariant, Task<bool>> ensureCached,
        Action<int, int, AnimationCatalogEntry> progress,
        Action<AnimationCatalogEntry, Exception> failure,
        CancellationToken token)
    {
        var entries = catalog.Entries.Where(e => e.SourceKind == "Vanilla" && e.EmoteId > 0)
            .OrderBy(e => e.Emotion, StringComparer.Ordinal)
            .ThenBy(e => e.Name, StringComparer.OrdinalIgnoreCase)
            .ToArray();
        int cached = 0, exported = 0, failed = 0;
        for (var index = 0; index < entries.Length; index++)
        {
            token.ThrowIfCancellationRequested();
            var entry = entries[index];
            progress(index, entries.Length, entry);
            try
            {
                var variant = entry.Variants.Single(v => v.VariantId == entry.DefaultVariantId);
                if (await ensureCached(entry, variant).ConfigureAwait(false))
                    cached++;
                else
                    exported++;
            }
            catch (Exception exception) when (exception is not OperationCanceledException)
            {
                failed++;
                failure(entry, exception);
            }
        }

        return (cached, exported, failed);
    }
}
