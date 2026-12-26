#!/usr/bin/env perl
use strict;
use warnings;
use Archive::Tar;
use File::Copy qw(copy);
use File::Temp qw(tempdir);
use FindBin;

chdir "$FindBin::Bin/.." or die $!;
my $name = 'bsdfdisk-freebsd-test.tar.gz';
my $tmp = tempdir(CLEANUP => 1);
my $tar = Archive::Tar->new;
my @files = qw(module.info bsdfdisk-lib.pl log_parser.pl lang/en lang/hu
               defaultacl negativeacl acl_security.pl
               help/intro.html help/intro.hu.html images/icons.map
               backups.cgi change_slice_label.cgi create_part.cgi create_slice.cgi
               dataset.cgi delete_part.cgi delete_slice.cgi disk_table.cgi edit_disk.cgi edit_part.cgi
               edit_slice.cgi expand.cgi export_pool.cgi format.cgi fsck.cgi index.cgi install_tool.cgi newfs.cgi
               newfs_form.cgi part_form.cgi pool.cgi resize.cgi save_part.cgi
               save_slice.cgi save_slice_label.cgi slice_form.cgi smart.cgi
               zfs_create.cgi zvol_create.cgi);
my %included = map { $_ => 1 } @files;
die "Missing index.cgi\n" unless $included{'index.cgi'};

for my $file (@files) {
    open my $fh, '<:raw', $file or die "$file: $!";
    local $/;
    my $data = <$fh>;
    die "Empty file: $file\n" unless length $data;
    $data =~ s/\r\n/\n/g;
    if ($file =~ /\.(?:pl|cgi)$/) {
        while ($data =~ m{(?<![\w/])(\w+\.cgi)\b}g) {
            die "$file references missing $1\n" unless $included{$1};
        }
    }
    my $cgi = $file =~ /\.cgi$/;
    die "Invalid interpreter in $file\n" if $cgi && $data !~ m{\A#!/usr/local/bin/perl\n};
    $tar->add_data("bsdfdisk/$file", $data, {
        mode => $cgi ? 0755 : 0644, uid => 0, gid => 0, uname => 'root', gname => 'wheel'
    }) or die $tar->error;
}

my @tests = glob('t/*.t');
die "Missing tests\n" unless @tests;
chdir $tmp or die $!;
$tar->write($name, 1) or die $tar->error;
my $check = Archive::Tar->new($name, 1) or die Archive::Tar->error;
for my $entry ($check->get_files) {
    my $path = $entry->full_path;
    die "Unexpected path: $path\n" unless $path =~ m{\Absdfdisk/(.+)\z} && delete $included{$1};
    die "Invalid mode: $path\n" unless $entry->mode == ($path =~ /\.cgi$/ ? 0755 : 0644);
    die "Content mismatch: $path\n" unless $entry->get_content eq $tar->get_content($path);
}
die "Incomplete archive\n" if keys %included;
$check->extract or die $check->error;
chdir 'bsdfdisk' or die $!;
# Add the test harness to the unpacked copy only, never to the Webmin tree.
mkdir 't' or die $!;
for my $test (@tests) {
    copy("$FindBin::Bin/../$test", $test) or die "$test: $!";
}
system('prove', 't') == 0 or die "Module tests failed\n";
chdir "$FindBin::Bin/.." or die $!;
copy("$tmp/$name", $name) or die "$name: $!";
print "$name: ", scalar(@files), " files\n";
