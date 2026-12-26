#!/usr/local/bin/perl
# Create a filesystem on a partition

use strict;
use warnings;
no warnings 'redefine';
no warnings 'uninitialized';
require './bsdfdisk-lib.pl';
our ( %in, %text, $module_name );
&ReadParse();
begin_disk_write();
&error_setup( $text{'newfs_err'} );

# Get the disk and slice
$in{'device'} =~ /^[a-zA-Z0-9_\/.-]+$/
  or &error( $text{'disk_edevice'} || 'Invalid device' );
$in{'device'} !~ /\.\./  or &error( $text{'disk_edevice'} || 'Invalid device' );
$in{'slice'}  =~ /^\d+$/ or &error( $text{'slice_egone'} );
$in{'part'}   =~ /^[a-z]$/ or &error( $text{'part_egone'} ) if $in{'part'};
my @disks = &list_disks_partitions();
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

# Safety checks: do not run newfs on boot partitions or in-use devices
my $type_error = ufs_target_error($disk, $object);
error($type_error) if $type_error;
my $guard = partition_write_error($disk, $slice, $part);
error($guard) if $guard;
error($text{'write_busy'}) if !$part && $slice->{'scheme'};
error($text{'write_changed'}) unless $in{'identity'} eq partition_identity($slice, $part);
error($text{device_confirm_error}) unless ($in{confirm_device} // '') eq $object->{device};

# Validate inputs
my $newfs = {};
$in{'free_def'}
  || ( $in{'free'} =~ /^\d+$/ && $in{'free'} >= 0 && $in{'free'} <= 100 )
  || &error( $text{'newfs_efree'} );
$newfs->{'free'} = $in{'free_def'} ? undef : $in{'free'};
$newfs->{'trim'} = $in{'trim'};
if (!$in{label_def} || length($in{label} // '')) {
    my $invalid = label_input_error('UFS', $in{label});
    error($invalid) if $invalid;
}
$newfs->{'label'} = $in{'label_def'} ? undef : $in{'label'};

&ui_print_unbuffered_header( $object->{'desc'}, $text{'part_newfs'}, "" );

# Do the creation
print &text(
    'newfs_creating', "<tt>" . &html_escape( $object->{'device'} ) . "</tt>"
  ),
  "<br>\n";
print "<pre>\n";
my $cmd = &get_create_filesystem_command( $disk, $slice, $part, $newfs );
&additional_log( 'exec', undef, $cmd );
my $out = &backquote_command( $cmd . " 2>&1" );
my $rc = $? || !defined $out;
foreach my $line ( split( /\n/, $out ) ) {
    $line =~ s/[^\x09\x0A\x0D\x20-\x7E]//g;
    print &html_escape($line) . "\n";
}
print "</pre>";
if ($rc) {
    print text('newfs_failed',html_escape($cmd)), "<p>\n";
}
else {
    # newfs -L labels the filesystem. Preserve the separate GPT label.
    my $fs = filesystem_signature($object->{'device'});
    my $verified = ($fs // '') eq 'ufs';
    print $verified ? $text{'newfs_done'} : $text{'ufs_unverified'}, "<p>\n";
    print html_escape($text{'fs_detected'}), " <strong>",
        html_escape($fs ? uc($fs) : $text{'fs_unknown'}), "</strong><p>\n";
    if ($verified && $object->{type} eq 'freebsd-ufs') {
        my $args = 'device='.urlize($disk->{device}).'&amp;slice='.urlize($slice->{number});
        my $url = $part ? "edit_part.cgi?$args&amp;part=".urlize($part->{letter}) : "edit_slice.cgi?$args";
        print "<a href='$url#ufs-management'>",html_escape($text{ufs_manage}),"</a>\n";
    }
    &webmin_log( "newfs", $in{'part'} ne '' ? "part" : "object",
        $object->{'device'}, { %$object, filesystem => 'ufs', verified => $verified ? 1 : 0 } );
}

end_disk_write();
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
