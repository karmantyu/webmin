use strict;
use warnings;
use Test::More;
use FindBin;
use Encode qw(decode FB_CROAK);
my $root = "$FindBin::Bin/..";
sub entries {
    my ($lang) = @_;
    open my $fh, '<:raw', "$root/lang/$lang" or die $!;
    my %lines;
    while (my $raw = <$fh>) {
        my $line = decode('UTF-8',$raw,FB_CROAK);
        next if $line =~ /^\s*(?:#|$)/;
        $line =~ /^(\w+)=(.+)/ or die "Malformed $lang entry: $line";
        my ($key,$value)=($1,$2);
        die "Duplicate $key in $lang" if exists $lines{$key};
        $lines{$key} = join(',',sort ($value =~ /(\$\d+)/g));
    }
    return \%lines;
}
my $keys = entries('en');
is_deeply(entries('hu'),$keys,'Hungarian keys and placeholders match English');
my %missing;
opendir(my $dir,$root) or die $!;
for my $file (grep { /\.cgi$/ || $_ eq 'bsdfdisk-lib.pl' } readdir $dir) {
    open my $fh,'<',"$root/$file" or die $!;
    while (<$fh>) {
        while (/\$text\{['"](\w+)['"]\}/g) {
            $missing{$1} = $file unless exists $keys->{$1};
        }
    }
}
is_deeply(\%missing,{},'all literal language references exist');
done_testing();
