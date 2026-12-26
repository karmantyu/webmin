#!/usr/local/bin/perl
use strict;
use warnings;
require './bsdfdisk-lib.pl';
our ( %in, %text, $module_config_directory );
ReadParse();
local $ENV{'LC_ALL'} = 'C';
error_setup($text{'grow_err'});

my $stage = $in{'stage'} // '';
growth_request_method($stage)
  && $stage =~ /\A(?:preview|apply)?\z/
  && ($stage ne 'apply' || $in{'confirm'})
  or error($text{'grow_request'});

# Serialize confirmations before reading the layout. A stale absolute size
# could otherwise shrink a partition that another request just enlarged.
my $lock = "$module_config_directory/resize";
if ($stage eq 'apply') {
    require_disk_access('partitions');
    lock_file($lock) or error($text{'grow_unavailable'});
}
my ($disk, $slice, $part) = growth_request_objects(\%in);
my $zfs = !$part && $slice->{type} eq 'freebsd-zfs';
my $pool;
if ($zfs) {
    my $base = growth_partition($disk,$slice) or error($text{'grow_unavailable'});
    $pool = zfs_partition_pool($disk,$slice,$base) or error(html_escape($base->{resize_error} || $text{'expand_pool'}));
}
my $plan = growth_target($disk, $slice, $part, $pool) or error($text{'grow_unavailable'});
my $target = $plan->{'target'};
my $dev = $target->{'device'};
my $old = $target->{'blocks'};
my $start = $target->{'startblock'};
my $max = $plan->{'max'};
my $ss = $plan->{'sectorsize'};
my @status = fdisk::device_status($dev);
error($text{'grow_unavailable'}) if !$zfs && (($part && @status) || $status[2]
  || is_boot_partition($target, $disk->{'mounts'}) || get_all_zfs_info()->{$dev});

my %allowed = ( 'freebsd-ufs' => qr/ufs/, 'linux-data' => qr/ext2fs/,
                'ms-basic-data' => qr/ntfs|msdosfs|exfat/ );
my $pattern = $allowed{$target->{'type'}};
my $fs = $zfs ? 'zfs' : filesystem_signature($dev);
# A new GPT UFS partition can be enlarged before newfs. Never treat a
# failed probe, a different signature or a ZFS member as unformatted.
my $unrecognized = !$part && $target->{type} eq 'freebsd-ufs'
    && defined($fs) && $fs eq '';
error($text{'grow_fs'}) unless $zfs || $unrecognized
    || ($pattern && defined($fs) && $fs =~ /\A$pattern\z/);
my $provider = growth_provider($plan, $old) or error($text{'grow_unavailable'});
my $uuid = $provider->{'rawuuid'} // '';
my $snapshot = join ':', $dev, $plan->{'scheme'}, $plan->{'index'}, $uuid, $fs,
    $slice->{'startblock'}, $slice->{'blocks'}, $start, $old, $max, $ss;
my $new = $in{'new_blocks'} // '';
my $pool_key = sub { join '|', @{$_[0]}{qw(name id member_guid path size extra bootfs rootfs boot_mounts)} };
$snapshot .= ':' . $pool_key->($pool) if $zfs;
if ($stage eq 'preview') {
    my $mode = $in{'mode'} // 'total';
    if ($mode eq 'max') {
        $new = $max;
    }
    else {
        $mode =~ /\A(?:total|add)\z/ or error($text{'size_invalid'});
        $new = size_in_blocks($new, $in{'unit'} // 'blocks', $ss)
          or error(text('grow_range', $old + 1, $max));
        $new += $old if $mode eq 'add';
    }
}
if ($stage) {
    $new =~ /\A[1-9][0-9]{0,18}\z/ && $new > $old && $new <= $max
      or error(text('grow_range', $old + 1, $max));
    my $expected = $stage eq 'apply' ? "$snapshot:$new" : $snapshot;
    ($in{'snapshot'} // '') eq $expected or error($text{'grow_changed'});
}

my $pool_after;
if ($stage eq 'apply') {
    my $backup = backup_partition_tables($disk);
    error($backup) if $backup;
    if ($zfs) {
        my $fresh = zfs_partition_pool($disk,$slice,$plan);
        error($text{'grow_changed'}) unless $fresh && $pool_key->($fresh) eq $pool_key->($pool)
            && (live_member_guid($fresh) // '') eq $fresh->{member_guid};
    }
    else {
        my $fresh = filesystem_signature($dev);
        error($text{'grow_changed'}) unless defined $fresh && $fresh eq $fs;
    }
    my $current = growth_provider($plan, $old);
    error($text{'grow_changed'}) unless $current && ($current->{'rawuuid'} // '') eq $uuid;
    my $cmd = "gpart resize -i $plan->{'index'} -s $new " . quote_path($plan->{'parent'});
    my $out = backquote_command("$cmd 2>&1");
    my $failed = $? || !defined $out;
    my $result = $failed ? undef : growth_provider($plan, $new);
    my $verified = $result && ($result->{'rawuuid'} // '') eq $uuid;
    if ($verified && $zfs) {
        my $now = zfs_growth_info($dev, $new * $ss, $uuid);
        $pool_after = $now if $now && !$now->{group} && $now->{id} eq $pool->{id}
            && $now->{name} eq $pool->{name} && $now->{path} eq $pool->{path}
            && $now->{size} >= $pool->{size};
    }
    unlock_file($lock);
    error(text('grow_failed', html_escape($out // ''))) if $failed;
    webmin_log('grow', $part ? 'part' : 'slice', $dev,
        { old_blocks => $old, new_blocks => $new, verified => $verified ? 1 : 0 });
    error($text{'grow_verify'}) unless $verified;
}

my $size = sub { text('grow_blocks', $_[0], nice_size($_[0] * $ss)) };
my $warn = $zfs ? $text{'pool_resize_hint'} : $text{'grow_warn'};
$warn .= ' '.html_escape(text('pool_boot_warn',@$pool{qw(bootfs rootfs)}))
    if $zfs && $pool->{bootfs} ne '-';
my @hidden = ( [ 'device', $disk->{'device'} ], [ 'slice', $slice->{'number'} ] );
push @hidden, [ 'part', $part->{'letter'} ] if $part;
ui_print_header(undef, $text{'grow_title'}, '');
if ($stage eq 'apply' && !$zfs) {
    print ui_alert_box($unrecognized ? $text{grow_done_raw} : $text{grow_done}, 'success');
}
if (!$stage) {
    print ui_form_start('resize.cgi', 'post');
    print ui_hidden(@$_) foreach @hidden;
    print ui_hidden('stage', 'preview'), ui_hidden('snapshot', $snapshot);
}
print ui_table_start($text{'grow_title'}, undef, 2);
print ui_table_row($text{'part_device'}, html_escape($dev).($fs ? ' ('.html_escape($fs).')' : ''));
print ui_table_row($text{'expand_name_zfs'},html_escape("$pool->{name} ($pool->{id})")) if $zfs;
print ui_table_row($text{'part_start'}, $start);
print ui_table_row($text{'grow_old'}, $size->($old));
print ui_table_row($text{'grow_old_end'}, $start + $old - 1);
if (!$stage) {
    print ui_table_row($text{'grow_max'}, $size->($max));
    print ui_table_row($text{'size_mode'}, ui_select('mode','total',
        [['total',$text{'size_total'}],['add',$text{'size_add'}],['max',$text{'size_max'}]]));
    print ui_table_row(text('grow_input', $ss), ui_textbox('new_blocks', $max, 20)
        . ' ' . ui_select('unit','blocks',[size_units()]));
}
else {
    print ui_table_row($text{'grow_new'}, $size->($new));
    print ui_table_row($text{grow_delta}, '<strong>'.$size->($new - $old).'</strong>');
    print ui_table_row($text{'grow_new_end'}, $start + $new - 1);
    print ui_table_row($text{'grow_after'}, $size->($max - $new));
    foreach my $row (['size_before',$old], ['size_after',$new]) {
        my $pct = sprintf('%.6f', 100 * $row->[1] / $max);
        print ui_table_row($text{$row->[0]},
          "<div style='background:#258251;height:1.2em'><div style='height:100%;width:$pct%;background:#2772bb'></div></div>");
    }
    print ui_table_row($text{'size_key'}, $text{'size_scale'});
}
print ui_table_end();
print '<p>',html_escape($text{ufs_unrecognized}),'</p>' if $unrecognized && $stage ne 'apply';
if (!$stage) {
    print ui_alert_box($warn, 'warning');
    print ui_form_end([ [ undef, $text{'grow_preview'} ] ]);
}
elsif ($stage eq 'preview') {
    print ui_alert_box($warn, 'warning');
    print table_backup_offer($disk) if $zfs;
    push @hidden, [ 'stage', 'apply' ], [ 'new_blocks', $new ], [ 'snapshot', "$snapshot:$new" ];
    print danger_controls(ui_confirmation_form('resize.cgi', text('grow_question', html_escape($dev)),
        \@hidden, [ [ 'confirm', $text{'grow_apply'} ] ]));
}
else {
    if ($zfs) {
        print '<p><strong>',html_escape($text{pool_resized}),'</strong></p>';
        print $pool_after ? zfs_capacity_notice($pool_after,$pool)
                          : '<p role="alert">'.html_escape($text{pool_capacity_unknown}).'</p>';
        print expansion_button('zfs', join('',map { ui_hidden(@$_) } @hidden))
            if !$pool_after || $pool_after->{extra} || $pool_after->{size} == $pool->{size};
    }
    print expansion_button('ufs', \@hidden) if $fs eq 'ufs';
}
my $args = 'device=' . urlize($disk->{'device'}) . '&slice=' . $slice->{'number'};
if ($part) {
    ui_print_footer("edit_part.cgi?$args&part=$part->{'letter'}", $text{'part_return'});
}
else {
    ui_print_footer("edit_slice.cgi?$args", $text{'slice_return'});
}
