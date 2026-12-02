.class public LXmsromAudioTestContext;
.super Landroid/content/ContextWrapper;

.field public final mode:I
.field public final plug:I

.method public constructor <init>(II)V
    .registers 4
    const/4 v0, 0x0
    invoke-direct {p0, v0}, Landroid/content/ContextWrapper;-><init>(Landroid/content/Context;)V
    iput p1, p0, LXmsromAudioTestContext;->mode:I
    iput p2, p0, LXmsromAudioTestContext;->plug:I
    return-void
.end method

.method public registerReceiver(Landroid/content/BroadcastReceiver;Landroid/content/IntentFilter;I)Landroid/content/Intent;
    .registers 7
    iget v0, p0, LXmsromAudioTestContext;->mode:I
    const/4 v1, 0x1
    if-eq v0, v1, :missing
    const/4 v1, 0x2
    if-eq v0, v1, :security
    const/4 v1, 0x3
    if-eq v0, v1, :failure
    new-instance v1, Landroid/content/Intent;
    invoke-direct {v1}, Landroid/content/Intent;-><init>()V
    const/4 v2, 0x4
    if-eq v0, v2, :done
    const-string v0, "plugged"
    iget v2, p0, LXmsromAudioTestContext;->plug:I
    invoke-virtual {v1, v0, v2}, Landroid/content/Intent;->putExtra(Ljava/lang/String;I)Landroid/content/Intent;
    :done
    return-object v1
    :missing
    const/4 v0, 0x0
    return-object v0
    :security
    new-instance v0, Ljava/lang/SecurityException;
    invoke-direct {v0}, Ljava/lang/SecurityException;-><init>()V
    throw v0
    :failure
    new-instance v0, Ljava/lang/IllegalStateException;
    invoke-direct {v0}, Ljava/lang/IllegalStateException;-><init>()V
    throw v0
.end method
