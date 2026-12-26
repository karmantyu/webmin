#!/usr/local/bin/perl
# Check the filesystem on a partition

use strict;
use warnings;
no warnings 'redefine';
no warnings 'uninitialized';
require './bsdfdisk-lib.pl';
our ( %in, %text, $module_name );
&ReadParse();
&error_setup( $text{'fsck_err'} );
my $repair = ($in{repair} // '') eq '1';
begin_disk_write() if $repair;

# Get the disk and slice
my @disks = &list_disks_partitions();
$in{'device'} =~ /^[a-zA-Z0-9_\/.-]+$/
  or &error( $text{'disk_edevice'} || 'Invalid device' );
$in{'device'} !~ /\.\./  or &error( $text{'disk_edevice'} || 'Invalid device' );
$in{'slice'}  =~ /^\d+$/ or &error( $text{'slice_egone'} );
$in{'part'}   =~ /^[a-z]$/ or &error( $text{'part_egone'} ) if $in{'part'};
my ($disk) = grep { $_->{'device'} eq $in{'device'} } @disks;
$disk || &error( $text{'disk_egone'} );
my ($slice) = grep { $_->{'number'} eq $in{'slice'} } @{ $disk->{'slices'} };
$slice || &error( $text{'slice_egone'} );
my ( $object, $part );

if ( $in{'part'} ne '' ) {
    ($part) = grep { $_->{'letter'} eq $in{'part'} } @{ $slice->{'parts'} };
    $part || &error( $text{'part_egone'} );
    $object = $part;
}
else {
    $object = $slice;
}

my $dev = $object->{device};
my $guard = partition_write_error($disk,$slice,$part);
error($guard) if $guard;
error($text{write_busy}) if !$part && $slice->{scheme};
my $cmd = get_check_filesystem_command($disk,$slice,$part,$repair)
    or error($text{fsck_unrecognized});
my $identity = partition_identity($slice,$part);
if ($repair) {
    error($text{write_changed}) unless ($in{identity} // '') eq $identity;
    error($text{device_confirm_error}) unless ($in{confirm_device} // '') eq $dev;
}
ui_print_unbuffered_header($object->{desc},$text{fsck_title},'');
print text('fsck_checking','<tt>'.html_escape($dev).'</tt>'),"<br>\n";
additional_log('exec',undef,$cmd);
my $out = backquote_command("$cmd 2>&1");
my $status = $?;
end_disk_write() if $repair;
print '<pre>',html_escape($out // ''),'</pre>';
if (defined $out && !$status) {
    print $text{fsck_done};
}
else {
    print $text{fsck_failed};
    if (!$repair && disk_access('partitions') && defined $out && $status > 0 && !($status & 127) && ($status >> 8) < 126) {
        print ui_alert_box($text{fsck_repair_warn},'warning'),table_backup_offer($disk);
        print ui_form_start('fsck.cgi','post'),ui_hidden('device',$disk->{device}),
            ui_hidden('slice',$slice->{number}),ui_hidden('identity',$identity),ui_hidden('repair',1);
        print ui_hidden('part',$part->{letter}) if $part;
        print confirm_device_field($dev),danger_controls(ui_form_end([[undef,$text{fsck_fix2}]]));
    }
}
webmin_log('fsck',$part ? 'part' : 'object',$dev,{%$object,repair=>$repair,status=>$status});

if ( $in{'part'} ne '' ) {
    my $url_device = &urlize( $in{'device'} );
    my $url_slice  = &urlize( $in{'slice'} );
    my $url_part   = &urlize( $in{'part'} );
    &ui_print_footer(
        "edit_part.cgi?device=$url_device&slice=$url_slice&part=$url_part",
        $text{'part_return'}
    );
}
else {
    my $url_device = &urlize( $in{'device'} );
    my $url_slice  = &urlize( $in{'slice'} );
    &ui_print_footer(
        "edit_slice.cgi?device=$url_device&slice=$url_slice",
        $text{'slice_return'} );
}
