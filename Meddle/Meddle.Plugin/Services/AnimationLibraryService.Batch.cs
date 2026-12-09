using FFXIVClientStructs.FFXIV.Client.Game.Character;
using FFXIVClientStructs.FFXIV.Client.Graphics.Scene;
using Meddle.Plugin.Models;
using Microsoft.Extensions.Logging;

namespace Meddle.Plugin.Services;

public sealed partial class AnimationLibraryService
{
    private CancellationTokenSource? preparation;
    private int emoteProgress;
    private int emoteTotal;

    public int EmoteProgress => Volatile.Read(ref emoteProgress);
    public int EmoteTotal => Volatile.Read(ref emoteTotal);

    public void CancelPreparation() => preparation?.Cancel();

    // Called only by the Dalamud UI. No live pointers cross the worker boundary.
    public unsafe bool StartPlayerLibrary()
    {
        try
        {
            var player = objectTable.LocalPlayer;
            if (clientState.IsGPosing || player is null || !player.IsValid() || player.Address == 0)
                throw new InvalidOperationException("Log in and exit Group Pose before building the library.");

            var draw = ((Character*)player.Address)->DrawObject;
            if (draw == null || draw->Object.GetObjectType() != ObjectType.CharacterBase
                || ((CharacterBase*)draw)->GetModelType() != CharacterBase.ModelType.Human
                || ((CharacterBase*)draw)->Skeleton == null)
                throw new InvalidOperationException("Wait for your human player rig to finish loading.");

            var race = checked((ushort)((Human*)draw)->RaceSexId);
            var skeleton = StructExtensions.GetParsedSkeleton((CharacterBase*)draw);
            return StartPrepareLibrary(race, QuickBlendExportService.FindFaceSkeletonToken(skeleton, race));
        }
        catch (Exception exception)
        {
            LastError = exception.Message;
            Status = "Could not capture the current player rig.";
            logger.LogError(exception, "Could not read the animation library rig");
            return false;
        }
    }

    private async Task ExportEmotesAsync(AnimationCatalog active, ushort race, string? face, CancellationToken token)
    {
        var result = await PlayerEmoteBatch.RunAsync(active, async (entry, variant) =>
        {
            var request = new AnimationLibraryRequest(QueueSchemaVersion, Guid.NewGuid().ToString("D"),
                active.GameVersion, entry.EntryId, entry.EmoteId, variant.VariantId, race, face);
            ValidateRequest(request);
            ValidateVariantRequest(request, variant);

            // Interactive requests can run between emotes, even during a cold build.
            await operationGate.WaitAsync(token).ConfigureAwait(false);
            try
            {
                var bundle = await EnsureBundleAsync(active, entry, variant, request, token).ConfigureAwait(false);
                if (bundle.Manifest.Props.Any(p => p.AssetStatus == AnimationPropAssetStatuses.ExportFailed)
                    || bundle.Manifest.VisualEffects.Any(v => v.AssetStatus == AnimationVfxAssetStatuses.ExportFailed))
                    throw new InvalidDataException("A prop or effect failed to export. Retry to complete this bundle.");
                return bundle.Cached;
            }
            finally
            {
                operationGate.Release();
            }
        }, (done, total, entry) =>
        {
            Volatile.Write(ref emoteProgress, done);
            Volatile.Write(ref emoteTotal, total);
            Status = $"Preparing {entry.Emotion} / {entry.Name} (c{race:D4}, {face ?? "no face"})";
        }, (entry, exception) =>
        {
            LastError = $"{entry.Name}: {exception.Message}";
            logger.LogWarning(exception, "Could not prepare player emote {EntryId} ({Name}): {Reason}",
                entry.EntryId, entry.Name, exception.Message);
        }, token).ConfigureAwait(false);

        Volatile.Write(ref emoteProgress, EmoteTotal);
        Status = $"Player library c{race:D4}/{face ?? "no face"}: {result.Exported} exported, " +
                 $"{result.Cached} reused, {result.Failed} failed. Run again to retry missing bundles.";
        logger.LogInformation("{Summary}", Status);
    }

    private async Task<(AnimationBundleManifest Manifest, string Clip, string Bundle, bool Cached)> EnsureBundleAsync(
        AnimationCatalog active, AnimationCatalogEntry entry, AnimationCatalogVariant variant,
        AnimationLibraryRequest request, CancellationToken token)
    {
        if (entry.SourceKind == "Vanilla" && HasModifiedGameData)
            throw new InvalidOperationException("Restore modified live SqPack files before exporting vanilla emotes.");

        var root = GetBuildRoot(active);
        var clip = ResolveInside(root, ResolveClipRelativePath(variant, request));
        var path = ResolveInside(root, ResolveBundleRelativePath(variant, request));
        var cached = ReadValidBundle(path, entry, variant, request);
        if (cached is not null)
            return (cached, clip, path, true);

        var built = await BuildAnimationBundleAsync(active, entry, variant, request, clip, token)
            .ConfigureAwait(false);
        token.ThrowIfCancellationRequested();
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        AtomicWriteJson(path, built.Manifest, MaximumBundleJsonBytes);
        return (built.Manifest, clip, path, false);
    }
}
